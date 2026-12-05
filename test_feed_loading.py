import os, threading, time, unittest
from unittest.mock import patch
from datetime import datetime, timezone
from fastapi.testclient import TestClient
import world_server as ws
from test_fusion_v6 import obs

class FeedLoadingTests(unittest.TestCase):
    def setUp(self):
        self.release=threading.Event()
        self.client=TestClient(ws.app)
        self.env=patch.dict(os.environ,{'NASA_FIRMS_KEY':'test-secret'})
        self.env.start()
        with ws.LOCK:
            ws.CACHE.update(time=0,result=None,version=0)
            ws.FEED_ROWS.clear()
            ws.REFRESHING=False; ws.LAST_ATTEMPT=None
            for f in ws.FEED.values(): f.update(state='not_started',last_success=None,error=None)
    def tearDown(self):
        self.release.set()
        self.wait_for(lambda:not ws.REFRESHING)
        self.env.stop()
    def wait_for(self,condition):
        until=time.monotonic()+4
        while time.monotonic()<until:
            if condition(): return
            time.sleep(.01)
        self.fail('Background state did not arrive')
    def sample(self,source):
        p=obs(35,33,source=source)
        p.update(ts=int(time.time()),datetime=datetime.now(timezone.utc).isoformat())
        return p
    def test_first_feed_visible_while_second_downloads(self):
        def fake(source,key):
            if source=='MODIS': self.release.wait(4)
            return [self.sample(source)]
        with patch.object(ws,'download_source',side_effect=fake),patch.object(ws,'record_audit'):
            self.client.get('/api/world/feed-status')
            self.wait_for(lambda:ws.CACHE['result'] is not None)
            status=self.client.get('/api/world/feed-status').json()
            self.assertEqual(status['sources']['VIIRS']['state'],'online')
            self.assertEqual(status['sources']['MODIS']['state'],'downloading')
            self.assertEqual(self.client.get('/api/world/summary').json()['counts'],{'VIIRS':1,'MODIS':0})
            self.release.set();self.wait_for(lambda:not ws.REFRESHING)
            self.assertEqual(self.client.get('/api/world/summary').json()['raw_count'],2)
    def test_failure_reports_error_without_removing_success(self):
        def fake(source,key):
            if source=='MODIS': raise OSError('https://test-secret')
            return [self.sample(source)]
        with patch.object(ws,'download_source',side_effect=fake),patch.object(ws,'record_audit'):
            self.client.get('/api/world/feed-status'); self.wait_for(lambda:not ws.REFRESHING)
            status=self.client.get('/api/world/feed-status').json()
            self.assertEqual(status['sources']['MODIS']['state'],'error')
            self.assertNotIn('test-secret',str(status));self.assertTrue(status['snapshot_available'])
            self.assertEqual(self.client.get('/api/world/summary').json()['raw_count'],1)
    def test_missing_key_explicit(self):
        with patch.dict(os.environ,{'NASA_FIRMS_KEY':''}):
            status=self.client.get('/api/world/feed-status').json()
            self.assertFalse(status['snapshot_available']);self.assertEqual(status['sources']['VIIRS']['state'],'missing_key')
            self.assertEqual(self.client.get('/api/world/summary').status_code,503)
if __name__=='__main__': unittest.main()
