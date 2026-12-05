import unittest
from unittest.mock import patch
from datetime import datetime,timezone
from fastapi.testclient import TestClient
import sentinel3 as s3
import world_server as ws
from test_fusion_v6 import obs,T

class Sentinel3Tests(unittest.TestCase):
    def test_explicit_platform_not_combined_or_unknown(self):
        rows=[{'name':'copernicus:sentinel3a_slstr_level2_frp','title':'Fire Radiative Power'}, {'name':'copernicus:sentinel3ab_slstr_frp','title':'Combined Sentinel-3AB FRP'}]
        self.assertEqual(s3.find_layer(rows,'A','frp'),rows[0])
        self.assertIsNone(s3.find_layer(rows,'C','frp'))
    def test_temporal_and_location_checks(self):
        a=obs(35,33); e={'id':1,'examples':[a]}
        near={'lat':35.001,'lon':33,'ts':T+60,'platform':'Sentinel-3A','frp_mw':4}
        far={**near,'lat':35.1}; old={**near,'ts':T-10000}
        self.assertEqual(len(s3.match_points(e,[near,far,old],[])),1)
        self.assertFalse(s3.match_points(e,[near],[])[0]['ambiguous'])
        n={'id':2,'examples':[obs(35.002,33)]}
        self.assertTrue(s3.match_points(e,[near],[n])[0]['ambiguous'])
    def test_members_beyond_display_sample(self):
        e={'id':1,'examples':[obs(35.1,33)],'review_members':[obs(35,33)]}
        p={'lat':35,'lon':33,'ts':T}
        self.assertEqual(len(s3.match_points(e,[p],[])),1)
    def test_invalid_and_stale_features_rejected(self):
        def feature(t,lon=33):
            return {'id':'x','geometry':{'type':'Point','coordinates':[lon,35]},'properties':{'stamp':t,'FRP_MWIR':'12.5'}}
        stamp=datetime.fromtimestamp(T,timezone.utc).isoformat()
        payload={'type':'FeatureCollection','features':[feature(stamp),feature('invalid'),feature(stamp,300),feature('2020-01-01T00:00:00Z')]}
        out=s3.parse_features(payload,'stamp','A',T-60,T+60)
        self.assertEqual(len(out),1);self.assertEqual(out[0]['frp_mw'],12.5)
    def test_pairwise_chain_does_not_merge(self):
        a,b,c=[obs(35+i*.0048,33) for i in range(3)]
        self.assertTrue(ws.observations_compatible(a,b));self.assertTrue(ws.observations_compatible(b,c));self.assertFalse(ws.observations_compatible(a,c))
        index={}; groups=ws.fuse_observations([a,b,c],index)
        self.assertGreater(len(groups),1);self.assertEqual(sum(map(len,index.values())),3)
    def test_frp_history_and_night_counts(self):
        a=obs(35,33);a.update(frp='10',daynight='N');b=obs(35,33);b.update(frp='20');c=obs(35,33,60);c.update(frp='nan')
        ev=ws.fuse_observations([a,b,c])[0]
        self.assertEqual(ev['frp_peak_mw'],20);self.assertEqual(ev['night_count'],1);self.assertEqual(len(ev['frp_series']),1)
    def test_unavailable_provider_keeps_event(self):
        ev=ws.fuse_observations([obs(35,33)])[0]; original=[ev.copy()]
        with patch.object(ws,'load_world',return_value={'events':[ev]}),patch.object(s3,'capabilities',side_effect=OSError):
            r=TestClient(ws.app).get('/api/sentinel3/review',params={'event_id':ev['id'],'snapshot':ev['snapshot_group_id']})
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()['state'],'unavailable');self.assertFalse(r.json()['merged'])
        self.assertEqual([ev],original)
    def test_stale_event_identity_rejected(self):
        ev=ws.fuse_observations([obs(35,33)])[0]
        with patch.object(ws,'load_world',return_value={'events':[ev]}):
            r=TestClient(ws.app).get('/api/sentinel3/review',params={'event_id':ev['id'],'snapshot':'wrong'})
            self.assertEqual(r.status_code,409)
    def test_status_only_advertised_not_live(self):
        with patch.object(s3,'capabilities',return_value=[{'name':'copernicus:sentinel3a_slstr_level2_frp','title':'Fire Radiative Power'}]):
            r=TestClient(ws.app).get('/api/sentinel3/status'); self.assertEqual(r.status_code,200)
            self.assertNotIn('C',r.json()['platforms']);self.assertIsNotNone(r.json()['platforms']['A']['frp_features'])
    def test_night_filter(self):
        a=obs(35,33);a['daynight']='N';b=obs(45,33);b['daynight']='D';ev=ws.fuse_observations([a,b])
        with patch.object(ws,'load_world',return_value={'events':ev,'source_errors':{},'retrieved_at':'now'}):
            r=TestClient(ws.app).get('/api/world/map',params={'night_only':'true','zoom':12})
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()['visible_event_count'],1)
    def test_summary_excludes_member_index(self):
        with patch.object(ws,'load_world',return_value={'events':[],'member_index':{'x':[obs(35,33)]},'raw_count':1}):
            self.assertEqual(TestClient(ws.app).get('/api/world/summary').json(),{'raw_count':1})

if __name__=='__main__':unittest.main()
