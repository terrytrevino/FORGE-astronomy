"""Self-contained synthetic FITS and rejection tests. No external data/network."""
import io
import json
from pathlib import Path
import sys
import unittest
import zipfile
from dataclasses import replace
import numpy as np
import astropy.units as u
from astropy.coordinates import EarthLocation,SkyCoord
from astropy.io import fits
from astropy.time import Time, TimeDelta
from astropy.utils import iers
import batman
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"webapp"))
from transit_engine import Config, analyze, validate_uploads, sha, read_image, measure

def fixture(depth=.10, n=51):
    iers.conf.auto_download=False
    loc=EarthLocation.from_geodetic(-110*u.deg,32*u.deg,2000*u.m)
    sky=SkyCoord(30*u.deg,40*u.deg)
    t=Time("2024-01-15T10:00:00",scale="utc",location=loc)
    dates=t+TimeDelta(np.linspace(-9000,9000,n),format="sec")
    bj=(dates.tdb+dates.light_travel_time(sky)).jd
    tc=(t.tdb+t.light_travel_time(sky)).jd
    c=Config("Synthetic",30.,40.,-110.,32.,2000.,((18.,18.),(57.,18.),(40.,58.)),2.,tc,20.,8.,88.,.3,.2,1.5,4.,50000.,5.,8.,12.)
    p=batman.TransitParams();p.t0=tc;p.per=2.;p.rp=depth;p.a=8.;p.inc=88.;p.ecc=0.;p.w=90.;p.u=[.3,.2];p.limb_dark="quadratic"
    curve=batman.TransitModel(p,bj).light_curve(p)
    rng=np.random.default_rng(9)
    gy,gx=np.indices((80,80))
    out=[]
    for j,dt in enumerate(dates):
        image=np.full((80,80),500.)
        drift=.3*np.sin(j/12); trans=1+.02*np.cos(j/10)
        for k,(x,y) in enumerate(c.positions):
            amplitude=[12000,15000,11000][k]*trans*(curve[j] if k==0 else 1)
            image+=amplitude*np.exp(-((gx-x-drift)**2+(gy-y-drift)**2)/(2*1.4**2))
        image+=rng.normal(0,8,image.shape)
        h=fits.PrimaryHDU(image.astype(np.float32))
        h.header["DATE-OBS"]=(dt-TimeDelta(10,format="sec")).isot
        h.header["EXPTIME"]=20.
        buf=io.BytesIO();h.writeto(buf)
        out.append((f"frame-{j:03}.fits",buf.getvalue()))
    return c,out

class TransitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.c,cls.files=fixture()
    def test_recovery_and_integrity(self):
        s,p,b=analyze(self.files[::-1],self.c,bootstraps=20)
        self.assertLess(abs(s["area_ratio_fraction"]-.01),.0008)
        self.assertLess(abs(s["tc_bjd_tdb"]-self.c.expected_tc_bjd_tdb)*86400,45)
        self.assertLess(s["delta_bic_transit_minus_baseline"],-10)
        self.assertEqual(s["frames"],51)
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            m=json.loads(z.read("manifest.json"))
            self.assertEqual(len(m["inputs"]),51)
            self.assertEqual(set(z.namelist()),set(p))
            for x in m["products"]: self.assertEqual(sha(z.read(x["filename"])),x["sha256"])
        print("Synthetic recovered area ratio",s["area_ratio_fraction"],"RMS ppt",s["rms_ppt"],"delta BIC",s["delta_bic_transit_minus_baseline"])
    def test_duplicate_content(self):
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            validate_uploads(self.files[:-1]+[("other.fits",self.files[0][1])])
    def test_malformed(self):
        with self.assertRaisesRegex(ValueError,"Invalid primary FITS"):
            validate_uploads(self.files[:-1]+[("bad.fits",b"not FITS")])
    def test_traversal(self):
        with self.assertRaisesRegex(ValueError,"Invalid primary FITS"):
            validate_uploads(self.files[:-1]+[("../x.fits",self.files[-1][1])])
    def test_saturation(self):
        with self.assertRaisesRegex(ValueError,"linearity limit"):
            measure(read_image(self.files[0][1]),self.c.positions[0],replace(self.c,linearity_limit_adu=2000.))
    def test_missing_timing(self):
        with fits.open(io.BytesIO(self.files[-1][1])) as hd:
            del hd[0].header["DATE-OBS"];b=io.BytesIO();hd.writeto(b)
        with self.assertRaisesRegex(ValueError,"DATE-OBS"):
            validate_uploads(self.files[:-1]+[("no-time.fits",b.getvalue())])
    def test_invalid_geometry(self):
        with self.assertRaises(ValueError): replace(self.c,period_days=-1).validate()
    def test_missing_ephemeris_coverage(self):
        with self.assertRaisesRegex(ValueError,"Expected one observed transit"):
            analyze(self.files,replace(self.c,expected_tc_bjd_tdb=self.c.expected_tc_bjd_tdb+.5),bootstraps=20)
    def test_input_count(self):
        with self.assertRaisesRegex(ValueError,"Upload"): validate_uploads(self.files[:2])
if __name__=="__main__": unittest.main()
