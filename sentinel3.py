"""Independent Sentinel-3 evidence, never an incident identity oracle.
Public EUMETView WFS/WMS, Sentinel-3A and Sentinel-3B products only.
No credentials, no new dependencies. Missing/stale/ambiguous data fail open.
"""
import math
import re
import time
import threading
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
import requests
from fastapi import Query
from server import app

OWS = 'https://view.eumetsat.int/geoserver/ows'
WMS = 'https://view.eumetsat.int/geoserver/wms'
PLATFORMS = ('A', 'B')
MAX_POINTS = 1000
MAX_GAP = 90 * 60
MAX_DIST = 1.0
_lock = threading.Lock()
_cache = {}


def get_xml(params):
    r = requests.get(OWS, params=params, timeout=(5, 12))
    r.raise_for_status()
    root = ET.fromstring(r.content)
    if 'exception' in root.tag.lower():
        raise ValueError('OGC exception')
    return root


def cached(key, fn, ttl=600):
    with _lock:
        old = _cache.get(key)
        if old and time.monotonic()-old[0] < ttl:
            return old[1]
    result = fn()
    with _lock:
        if len(_cache) >= 128:
            _cache.pop(next(iter(_cache)))
        _cache[key] = (time.monotonic(), result)
    return result


def local(tag):
    return tag.rsplit('}',1)[-1]


def capabilities(service):
    def fetch():
        root = get_xml({'service':service,'request':'GetCapabilities', 'version':'2.0.0' if service=='WFS' else '1.3.0'})
        result = []
        for e in root.iter():
            if local(e.tag) != ('FeatureType' if service=='WFS' else 'Layer'):
                continue
            d = {local(c.tag): (c.text or '').strip() for c in e}
            if d.get('Name'):
                result.append({'name':d['Name'], 'title':d.get('Title','')})
        return result
    return cached(('caps',service),fetch,3600)


def for_platform(row, platform):
    # A/B are distinguished by explicit mission name, never inferred from an unspecified source.
    text = (row['name']+' '+row['title']).lower()
    return bool(re.search(r'sentinel[ _-]*3[ _-]*'+platform.lower()+r'(?![a-z0-9])',text))


def find_layer(rows, platform, kind):
    for r in rows:
        if not for_platform(r,platform):
            continue
        text = (r['name']+' '+r['title']).lower()
        if kind=='frp' and ('fire radiative power' in text or re.search(r'[_: -]frp\b',text)):
            return r
        if kind=='rgb' and 'olci' in text and ('rgb' in text or 'true colour' in text or 'true color' in text):
            return r
        if kind=='lst' and ('land surface temperature' in text or re.search(r'[_: -]lst\b',text)):
            return r
        if kind=='aod' and ('aerosol optical depth' in text or 'aerosol optical thickness' in text or re.search(r'[_: -]aod\b',text)):
            return r
    return None


def schema(name):
    def fetch():
        root=get_xml({'service':'WFS','version':'2.0.0','request':'DescribeFeatureType','typeNames':name})
        fields={e.attrib['name']:e.attrib.get('type','').lower() for e in root.iter() if local(e.tag)=='element' and 'name' in e.attrib}
        # Only use explicit temporal attributes. Never mistake a retrieval date for acquisition time.
        dates=[k for k,v in fields.items() if 'datetime' in v and re.search(r'time|date|acqui',k,re.I) and not re.search(r'creation|ingest|update|publish|processing|end',k,re.I)]
        dates.sort(key=lambda k: (not bool(re.search(r'acqui|observ|sensing|start',k,re.I)),k))
        geom=next((k for k,v in fields.items() if 'pointpropertytype' in v or 'geometrypropertytype' in v),None)
        if not dates or not geom or not all(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',k) for k in [dates[0],geom]):
            raise ValueError('No usable acquisition time/point geometry in provider schema')
        return dates[0],geom
    return cached(('schema',name),fetch,1800)


def parse_time(v):
    if not isinstance(v,str):
        return None
    try:
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        return int(d.timestamp()) if d.tzinfo is not None else None
    except (ValueError,OverflowError):
        return None


def number(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (ValueError,TypeError):
        return None


def parse_features(payload, time_field, platform, start, end):
    if payload.get('type')!='FeatureCollection' or not isinstance(payload.get('features'),list):
        raise ValueError('Provider did not return GeoJSON features')
    out=[]
    for f in payload['features']:
        g=f.get('geometry') or {}; p=f.get('properties') or {}
        if g.get('type')!='Point' or len(g.get('coordinates',[]))<2:
            continue
        lon,lat=map(number,g['coordinates'][:2]); ts=parse_time(p.get(time_field))
        if lon is None or lat is None or ts is None or not(-180<=lon<=180 and -90<=lat<=90 and start<=ts<=end):
            continue
        # EUMETView's FRP visualization is MWIR; accept explicitly named FRP fields only.
        frp=next((number(v) for k,v in p.items() if k.lower() in ('frp_mwir','frp','fire_radiative_power','fireradiativepower') and number(v) is not None and number(v)>0),None)
        out.append({'lat':lat,'lon':lon,'ts':ts,'platform':'Sentinel-3'+platform,'frp_mw':frp,'id':str(f.get('id') or '')})
    return out


def iso(ts):
    return datetime.fromtimestamp(ts,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def fetch_points(layer,platform,lat,lon,start,end):
    time_field,geom=schema(layer)
    dlat=.035; dlon=min(.2,.035/max(.175,math.cos(math.radians(lat))))
    # Split across the dateline; no global scan. Clip at poles.
    west,east=lon-dlon,lon+dlon
    ranges=[(west,east)] if west>=-180 and east<=180 else ([(west+360,180),(-180,east)] if west< -180 else [(west,180),(-180,east-360)])
    def fetch():
        points=[]; truncated=False; bad=0
        for w,e in ranges:
            query=f'BBOX({geom},{w:.6f},{max(-90,lat-dlat):.6f},{e:.6f},{min(90,lat+dlat):.6f},\'EPSG:4326\') AND {time_field} >= {iso(start)} AND {time_field} <= {iso(end)}'
            r=requests.get(OWS,params={'service':'WFS','version':'2.0.0','request':'GetFeature','typeNames':layer,'outputFormat':'application/json','srsName':'EPSG:4326','count':MAX_POINTS,'CQL_FILTER':query},timeout=(5,15))
            r.raise_for_status(); data=r.json(); parsed=parse_features(data,time_field,platform,start,end)
            points.extend(parsed); n=len(data['features']); bad+=n-len(parsed)
            total=data.get('numberMatched',data.get('totalFeatures'))
            truncated=truncated or n>=MAX_POINTS or (isinstance(total,int) and total>n)
        return {'points':points,'truncated':truncated,'unusable_records':bad}
    return cached(('pts',layer,round(lat,5),round(lon,5),start,end),fetch,300)


def distance(a,b):
    la,lb=math.radians(a['lat']),math.radians(b['lat'])
    h=math.sin((la-lb)/2)**2+math.cos(la)*math.cos(lb)*math.sin(math.radians(a['lon']-b['lon'])/2)**2
    return 12742*math.asin(min(1,math.sqrt(max(0,h))))


def match_points(event,points,neighbors):
    """Positive support only, not proof of same incident. Never delete events."""
    refs=event.get('review_members') or event.get('examples') or []
    hits=[]
    for p in points:
        near=[r for r in refs if abs(r['ts']-p['ts'])<=MAX_GAP and distance(r,p)<=MAX_DIST]
        if not near:
            continue
        other=[n['id'] for n in neighbors if any(abs(r['ts']-p['ts'])<=MAX_GAP and distance(r,p)<=MAX_DIST for r in (n.get('review_members') or n.get('examples',[])))]
        hits.append({**p,'matched_examples':len(near),'ambiguous':bool(other),'other_candidate_ids':other[:10],'nearest_km':round(min(distance(r,p) for r in near),3),'time_gap_min':round(min(abs(r['ts']-p['ts']) for r in near)/60,1)})
    return sorted(hits,key=lambda p:(p['ambiguous'],p['time_gap_min'],p['nearest_km']))


@app.get('/api/sentinel3/status')
def status():
    data={}; errors={}
    # A and B share the same two provider catalogues. Fetch WFS and WMS
    # concurrently so the slower service does not delay the other one.
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={service:pool.submit(capabilities,service) for service in ('WFS','WMS')}
        for service,job in jobs.items():
            try: data[service]=job.result()
            except Exception as exc: data[service]=[]; errors[service]=type(exc).__name__
    platforms={}
    for p in PLATFORMS:
        platforms[p]={'frp_features':find_layer(data['WFS'],p,'frp'),'frp_map':find_layer(data['WMS'],p,'frp'),'rgb':find_layer(data['WMS'],p,'rgb'),'lst':find_layer(data['WMS'],p,'lst'),'aod':find_layer(data['WMS'],p,'aod')}
    combined_rgb=next((r for r in data['WMS'] if r['name'].lower()=='copernicus:daily_sentinel3ab_olci_l1_rgb_fulres'),None)
    return {'platforms':platforms,'combined_rgb':combined_rgb,'errors':errors,'wms_url':WMS,'note':'Sentinel-3A/B layers advertised by the provider are not proof of current fire detections.'}


@app.get('/api/sentinel3/review')
def review(event_id:int=Query(...,ge=1),snapshot:str=Query(...,min_length=1,max_length=80)):
    import world_server as ws
    data=ws.load_world(); event=next((e for e in data['events'] if e['id']==event_id and e['snapshot_group_id']==snapshot),None)
    if event is None:
        from fastapi import HTTPException
        raise HTTPException(409,'Event changed on refresh; select it again')
    # Match at the most recent observation, not an old pass or current tile.
    start=event['latest']-MAX_GAP; end=event['latest']+MAX_GAP
    member_index=data.get('member_index',{})
    def with_members(e):
        return {**e,'review_members':member_index.get(e['snapshot_group_id'],e.get('examples',[]))}
    event=with_members(event)
    neighbors=[with_members(e) for e in data['events'] if e['id']!=event_id and distance(event,e)<=8 and e['latest']>=start-MAX_GAP and e['oldest']<=end+MAX_GAP]
    try: layers=capabilities('WFS')
    except Exception as exc: return {'state':'unavailable','error':type(exc).__name__,'hits':[],'sources':{},'merged':False}
    def one(p):
        layer=find_layer(layers,p,'frp')
        if not layer: return p,{'state':'not_advertised'},[]
        try:
            result=fetch_points(layer['name'],p,event['lat'],event['lon'],start,end)
            hits=match_points(event,result['points'],neighbors)
            return p,{'state':'partial' if result['truncated'] or result['unusable_records'] else 'ok','points':len(result['points']),'unusable':result['unusable_records']},hits
        except Exception as exc: return p,{'state':'unavailable','error':type(exc).__name__},[]
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(one,PLATFORMS))
    hits=[h for _,_,hh in results for h in hh]; sources={p:s for p,s,_ in results}
    state=('ambiguous' if any(h['ambiguous'] for h in hits) else 'partial_evidence' if hits and any(s['state'] in ('partial','unavailable') for s in sources.values()) else 'corroborated_candidate' if hits else 'no_matching_evidence' if any(s['state']=='ok' for s in sources.values()) else 'unavailable')
    return {'state':state,'hits':hits[:30],'sources':sources,'merged':False,'neighbor_count':len(neighbors),'note':'Time/location agreement does not establish incident identity. No observed hotspot is removed. Absence is not proof of no fire.'}
