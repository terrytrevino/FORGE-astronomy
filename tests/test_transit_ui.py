"""Streamlit integration: actual uploader widget and form, not HTTP/proxy load test."""
from pathlib import Path
import unittest
from streamlit.testing.v1 import AppTest
from test_transit_engine import fixture

PAGE=Path(__file__).resolve().parents[1]/"webapp/pages/1_Transit_Photometry.py"

class TransitUI(unittest.TestCase):
    def test_upload_form_download_and_isolation(self):
        c,files=fixture()
        app=AppTest.from_file(str(PAGE),default_timeout=30).run()
        self.assertFalse(app.exception)
        up=app.get("file_uploader")[0]
        up.set_value([(n,b,"application/fits") for n,b in files]).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Validated 51" in x.value for x in app.success))
        values={
          "Target name":c.target,"Target RA (ICRS degrees)":c.ra_deg,"Target Dec (ICRS degrees)":c.dec_deg,
          "Observatory longitude (degrees east)":c.longitude_deg,"Observatory latitude (degrees north)":c.latitude_deg,
          "Observatory elevation (m)":c.elevation_m,"Orbital period (days)":c.period_days,
          "Expected mid-transit (BJD TDB)":c.expected_tc_bjd_tdb,"Fixed scaled semimajor axis (a/R*)":c.a_over_rstar,
          "Fixed inclination (degrees)":c.inclination_deg,"Quadratic limb-darkening coefficient u1":c.limb_u1,
          "Quadratic limb-darkening coefficient u2":c.limb_u2,"Detector gain (electrons/ADU)":c.gain_e_per_adu,
          "Read noise (electrons)":c.read_noise_e,"Detector linearity limit (ADU)":c.linearity_limit_adu}
        for e in app.text_input: e.set_value(str(values[e.label]))
        app.text_area[0].set_value("\n".join(f"{x},{y}" for x,y in c.positions))
        app.checkbox[0].check()
        next(b for b in app.button if b.label=="Run scientific analysis").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error,[e.value for e in app.error])
        self.assertTrue(any(x.value=="Last completed analysis" for x in app.subheader))
        self.assertEqual(len(app.get("download_button")),1)
        self.assertLess(abs(app.session_state["transit_results"][1]["area_ratio_fraction"]-.01),.0008)
        fresh=AppTest.from_file(str(PAGE),default_timeout=30).run()
        self.assertFalse(fresh.get("download_button"))
        app.get("file_uploader")[0].clear().run()
        self.assertFalse(app.get("download_button"))

    def test_invalid_upload(self):
        _,files=fixture()
        app=AppTest.from_file(str(PAGE)).run()
        app.get("file_uploader")[0].set_value([(n,b,"application/fits") for n,b in files[:-1]]+[("bad.fits",b"bad","application/fits")]).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Invalid primary FITS" in x.value for x in app.error))
        self.assertFalse(app.get("download_button"))
if __name__=="__main__": unittest.main()
