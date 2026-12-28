"""Run: python -m unittest discover -s v013 -p 'test_*.py' -v"""
import io
import json
import sys
import unittest
import zipfile
from dataclasses import asdict
from pathlib import Path
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
from test_transit_engine import fixture
from webapp.transit_engine import sha
from v013.app import app,jobs

class API(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.config,cls.frames=fixture()
    def setUp(self):
        jobs.clear()
        self.client=TestClient(app)
    def session(self):
        r=self.client.post("/api/jobs");self.assertEqual(r.status_code,201)
        j=r.json();return "/api/jobs/"+j["id"],{"X-Forge-Token":j["token"]}
    def test_health_ui(self):
        self.assertEqual(self.client.get("/api/health").json()["version"],"0.13-pilot")
        self.assertIn("Transit photometry",self.client.get("/").text)
        self.assertEqual(self.client.get("/static/app.js").status_code,200)
    def test_isolation_limits_and_delete(self):
        path,h=self.session()
        self.assertEqual(self.client.get(path+"/status").status_code,404)
        self.assertEqual(self.client.get(path+"/status",headers={"X-Forge-Token":"incorrect"}).status_code,404)
        self.assertEqual(self.client.post("/api/jobs").status_code,409)
        self.assertEqual(self.client.put(path+"/frames",headers={**h,"X-FITS-Filename":"../a.fits"},content=b"x").status_code,400)
        self.assertEqual(self.client.put(path+"/frames",headers={**h,"X-FITS-Filename":"a.fits"},content=b"x").status_code,422)
        self.assertEqual(self.client.put(path+"/frames",headers={**h,"X-FITS-Filename":"a.fits","Content-Length":str(17*1024**2)},content=b"x").status_code,413)
        name,raw=self.frames[0]
        self.assertEqual(self.client.put(path+"/frames",headers={**h,"X-FITS-Filename":name},content=raw).status_code,200)
        self.assertEqual(self.client.put(path+"/frames",headers={**h,"X-FITS-Filename":"other.fits"},content=raw).status_code,409)
        self.assertEqual(self.client.post(path+"/preview",headers=h).status_code,422)
        self.assertEqual(self.client.delete(path,headers=h).status_code,204)
        self.assertEqual(self.client.get(path+"/status",headers=h).status_code,404)
    def test_full_pipeline(self):
        path,h=self.session()
        for name,raw in reversed(self.frames):
            r=self.client.put(path+"/frames",headers={**h,"X-FITS-Filename":name},content=raw)
            self.assertEqual(r.status_code,200,r.text)
        r=self.client.post(path+"/preview",headers=h);self.assertEqual(r.status_code,200,r.text)
        self.assertTrue(self.client.get(path+"/preview.png",headers=h).content.startswith(b"\x89PNG"))
        c=asdict(self.config)
        self.assertEqual(self.client.post(path+"/run",headers=h,json={**c,"period_days":-1}).status_code,422)
        r=self.client.post(path+"/run",headers=h,json=c);self.assertEqual(r.status_code,200,r.text)
        s=r.json()["summary"]
        self.assertEqual(s["frames"],51);self.assertLess(abs(s["area_ratio_fraction"]-.01),.0008)
        self.assertLess(abs(s["tc_bjd_tdb"]-self.config.expected_tc_bjd_tdb)*86400,45)
        self.assertEqual(s["bootstrap_requested"],100)
        self.assertEqual(self.client.get(path+"/status",headers=h).json()["state"],"complete")
        self.assertTrue(self.client.get(path+"/lightcurve.png",headers=h).content.startswith(b"\x89PNG"))
        with zipfile.ZipFile(io.BytesIO(self.client.get(path+"/result.zip",headers=h).content)) as z:
            m=json.loads(z.read("manifest.json"));self.assertEqual(len(m["inputs"]),51)
            for x in m["products"]:self.assertEqual(sha(z.read(x["filename"])),x["sha256"])
        print("API synthetic: area ratio",s["area_ratio_fraction"],"RMS ppt",s["rms_ppt"],"bootstrap successes",s["bootstrap_successes"])
        self.assertEqual(self.client.delete(path,headers=h).status_code,204)

if __name__=="__main__": unittest.main()
