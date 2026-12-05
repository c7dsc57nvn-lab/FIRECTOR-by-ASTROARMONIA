import json, tempfile, time, unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient
import world_server as ws
import sentinel3 as s3

class DecemberUpdateTests(unittest.TestCase):
    def test_sentinel3c_removed_everywhere(self):
        page=Path(__file__).with_name('index.html').read_text()
        self.assertNotIn('Sentinel-3C',page)
        self.assertNotIn('s3cStatus',page)
        self.assertNotIn('value="C"',page)
        self.assertEqual(s3.PLATFORMS,('A','B'))

    def test_cache_restore_preserves_original_retrieval_date(self):
        with tempfile.TemporaryDirectory() as d, patch.object(ws,'DISK_CACHE_DIR',Path(d)):
            now=int(time.time())
            sample={'lat':35.1,'lon':33.1,'source':'VIIRS','ts':now-10,'datetime':datetime.fromtimestamp(now-10,timezone.utc).isoformat(),
                    'frp':'12','confidence':'n','scan_km':'.4','track_km':'.4','daynight':'D'}
            ws._save_feed_to_disk('VIIRS',[sample])
            with ws.LOCK:
                ws.FEED_ROWS.clear();ws.CACHE.update(time=0,result=None,version=0)
                for f in ws.FEED.values():f.update(state='not_started',last_success=None,error=None)
            self.assertTrue(ws._restore_recent_feeds())
            with ws.LOCK:
                self.assertEqual(ws.FEED['VIIRS']['state'],'cached')
                self.assertEqual(ws.CACHE['result']['counts']['VIIRS'],1)
                self.assertTrue(ws.CACHE['result']['restored_cache'])
                self.assertLess(datetime.fromisoformat(ws.CACHE['result']['retrieved_at']).timestamp(),time.time()+1)
            self.assertEqual(TestClient(ws.app).get('/api/world/summary').status_code,200)
        with ws.LOCK:
            ws.FEED_ROWS.clear();ws.CACHE.update(time=0,result=None,version=0)
            for f in ws.FEED.values():f.update(state='not_started',last_success=None,error=None)

    def test_robots_and_sitemap(self):
        client=TestClient(ws.app)
        r=client.get('/robots.txt');self.assertEqual(r.status_code,200)
        self.assertIn('Allow: /',r.text)
        self.assertIn('Sitemap: https://firector-astroarmonia.onrender.com/sitemap.xml',r.text)
        s=client.get('/sitemap.xml');self.assertEqual(s.status_code,200)
        self.assertIn('<loc>https://firector-astroarmonia.onrender.com/</loc>',s.text)
        self.assertTrue(s.headers['content-type'].startswith('application/xml'))
        h=client.get('/');self.assertEqual(h.status_code,200)
        self.assertIn('link rel="canonical"',h.text)
        self.assertIn('FIRECTOR — Satellite Fire Monitoring',h.text)

if __name__=='__main__':unittest.main()
