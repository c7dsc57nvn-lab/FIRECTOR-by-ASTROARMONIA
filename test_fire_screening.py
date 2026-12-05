"""Check that screening reduces false alerts without deleting observations."""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient
import world_server as ws

NOW = int(datetime.now(timezone.utc).timestamp()) - 90

def obs(lat, lon, source='VIIRS', confidence='n', kind='', offset=0):
    dt = datetime.fromtimestamp(NOW+offset,timezone.utc)
    return {'lat':lat,'lon':lon,'source':source,'ts':NOW+offset,
            'datetime':dt.isoformat().replace('+00:00','Z'),
            'confidence':confidence,'frp':'12','scan_km':'0.4','track_km':'0.4',
            'daynight':'D','hotspot_type':kind}

class FireScreeningTests(unittest.TestCase):
    def test_csv_type_retained_without_inventing_vegetation(self):
        base={'latitude':'34','longitude':'33','acq_date':'2026-12-05','acq_time':'0845'}
        p=ws.parse_observation(base,'VIIRS')
        self.assertEqual(p['hotspot_type'],'')
        self.assertEqual(ws.parse_observation({**base,'type':'2'},'VIIRS')['hotspot_type'],'2')

    def test_around_vasiliko_industry_is_review_only(self):
        ev={'lat':34.7272,'lon':33.2900}
        p=obs(34.7272,33.2900)
        result=ws.screen_event(ev,[p])
        self.assertEqual(result['screening_status'],'industrial_review')
        self.assertIn('Vasilikos',result['screening_reason'])

    def test_type_2_static_heat_is_review_only(self):
        ev={'lat':30,'lon':33}
        result=ws.screen_event(ev,[obs(30,33,kind='2')],sites=[])
        self.assertEqual(result['screening_status'],'other_heat')

    def test_high_temperature_frp_alone_not_fire(self):
        p=obs(30,30);p['frp']='1000'
        e=ws.screen_event({'lat':30,'lon':30},[p],sites=[])
        self.assertEqual(e['screening_status'],'review')

    def test_low_confidence_only_not_silently_deleted(self):
        p=obs(30,30,confidence='l')
        e=ws.screen_event({'lat':30,'lon':30},[p],sites=[])
        self.assertEqual(e['screening_status'],'review')

    def test_two_instruments_candidate_not_confirmed(self):
        pts=[obs(30,30),obs(30.0002,30.0002,source='MODIS',confidence='70')]
        e=ws.screen_event({'lat':30,'lon':30},pts,sites=[])
        self.assertEqual(e['screening_status'],'candidate')

    def test_all_heat_remains_available_under_toggle(self):
        # Field classification is attached to every event; visibility is an API
        # option, not destructive elimination of raw NASA observations.
        pts=[obs(34.7272,33.2900),obs(30,30,kind='2'),
             obs(20,20),obs(20.0001,20.0001,source='MODIS',confidence='70')]
        snapshot=ws._build_snapshot(pts,{})
        self.assertEqual(snapshot['raw_count'],4)
        self.assertEqual(snapshot['event_count'],3)
        self.assertEqual(snapshot['screened_event_count'],1)
        self.assertEqual(snapshot['screening_counts']['industrial_review'],1)
        with patch.object(ws,'load_world',return_value=snapshot):
            with TestClient(ws.app) as c:
                args={'west':-180,'east':180,'south':-90,'north':90,'zoom':12}
                default=c.get('/api/world/map',params=args).json()
                all_points=c.get('/api/world/map',params={**args,'include_review':'true'}).json()
                self.assertEqual(default['visible_event_count'],1)
                self.assertEqual(all_points['visible_event_count'],3)

    def test_non_fire_legacy_event_visible_with_no_status_field(self):
        t=obs(33,33)
        ev=ws.fuse_observations([t])[0]
        with patch.object(ws,'load_world',return_value={'events':[ev],'retrieved_at':'not an ISO time','source_errors':{}}):
            response=TestClient(ws.app).get('/api/world/map',params={'zoom':12})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['visible_event_count'],1)

if __name__=='__main__':unittest.main()
