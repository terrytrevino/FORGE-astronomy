"""Configurable, offline differential transit photometry for calibrated images.

No network calls, private data, global output directories or target-specific defaults.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import platform
import re
import zipfile
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path, PurePath

import astropy.units as u
from astropy.coordinates import EarthLocation, SkyCoord
from astropy.io import fits
from astropy.time import Time, TimeDelta
from astropy.utils import iers
import batman
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
import numpy as np
from scipy.optimize import least_squares

MAX_FILES = 300
MAX_FILE = 16 * 1024**2
MAX_TOTAL = 256 * 1024**2
MAX_PIXELS = 4_000_000
MIN_FRAMES = 20
BOOTSTRAPS = 100

@dataclass(frozen=True)
class Config:
    target: str
    ra_deg: float
    dec_deg: float
    longitude_deg: float
    latitude_deg: float
    elevation_m: float
    positions: tuple[tuple[float, float], ...]  # target first, >=2 comparison stars; zero-based x,y
    period_days: float
    expected_tc_bjd_tdb: float
    tc_window_minutes: float
    a_over_rstar: float
    inclination_deg: float
    limb_u1: float
    limb_u2: float
    gain_e_per_adu: float
    read_noise_e: float
    linearity_limit_adu: float
    aperture_px: float = 5.0
    sky_inner_px: float = 8.0
    sky_outer_px: float = 12.0
    centroid_search_px: int = 5
    initial_rp: float = 0.10

    def validate(self):
        vals = [self.ra_deg, self.dec_deg, self.longitude_deg, self.latitude_deg,
                self.elevation_m, self.period_days, self.expected_tc_bjd_tdb,
                self.tc_window_minutes, self.a_over_rstar, self.inclination_deg,
                self.limb_u1, self.limb_u2, self.gain_e_per_adu, self.read_noise_e,
                self.linearity_limit_adu, self.aperture_px, self.sky_inner_px,
                self.sky_outer_px, self.initial_rp]
        if not self.target.strip() or len(self.target)>120 or not np.isfinite(vals).all():
            raise ValueError("Provide a target label and finite numeric parameters.")
        if not (0 <= self.ra_deg < 360 and -90 <= self.dec_deg <= 90 and
                -180 <= self.longitude_deg <= 180 and -90 <= self.latitude_deg <= 90 and
                -500 <= self.elevation_m <= 10000):
            raise ValueError("Invalid sky or observing-site coordinates.")
        if not (0.1 <= self.period_days <= 10000 and 2400000 < self.expected_tc_bjd_tdb < 2600000
                and 0.5 <= self.tc_window_minutes <= 180 and 1.1 < self.a_over_rstar <= 1000
                and 60 <= self.inclination_deg <= 90 and 0.005 <= self.initial_rp <= 0.3):
            raise ValueError("Invalid ephemeris or fixed circular-orbit geometry.")
        if self.limb_u1 < 0 or self.limb_u1+self.limb_u2 >= 1 or self.limb_u1+2*self.limb_u2 < 0:
            raise ValueError("Quadratic limb coefficients must describe a positive, limb-darkened profile.")
        if not (self.gain_e_per_adu > 0 and self.read_noise_e >= 0 and self.linearity_limit_adu > 0
                and 2 <= self.aperture_px < self.sky_inner_px < self.sky_outer_px <= 50
                and 2 <= self.centroid_search_px <= 12):
            raise ValueError("Check detector and aperture parameters.")
        if not 3 <= len(self.positions) <= 10 or any(len(p)!=2 for p in self.positions) or not np.isfinite(self.positions).all():
            raise ValueError("Enter the target and 2–9 comparison stars.")
        for j,p in enumerate(self.positions):
            for q in self.positions[:j]:
                if np.linalg.norm(np.array(p)-q) <= 2*self.sky_outer_px:
                    raise ValueError("Star sky annuli overlap. Select isolated sources.")

def sha(b): return hashlib.sha256(b).hexdigest()

def validate_uploads(uploads):
    """Validate bounds, safe names, unique content, then inspect primary headers.
    Inputs are (filename, immutable bytes); no extraction or filesystem writes.
    """
    if not MIN_FRAMES <= len(uploads) <= MAX_FILES:
        raise ValueError(f"Upload {MIN_FRAMES}–{MAX_FILES} calibrated FITS images.")
    total = sum(len(b) for _,b in uploads)
    if total > MAX_TOTAL:
        raise ValueError("Dataset exceeds 256 MiB; use a smaller field or local workflow.")
    names, hashes, records = set(), set(), []
    shape = None
    for name, raw in uploads:
        if (not re.fullmatch(r"[^/\\\x00-\x1f]{1,180}\.(?:fit|fits|fts)", name, re.I)
            or PurePath(name).name != name or not 2880 <= len(raw) <= MAX_FILE
            or len(raw) % 2880 != 0 or not raw.startswith(b"SIMPLE  =")):
            raise ValueError(f"Invalid primary FITS file: {name!r}")
        digest = sha(raw)
        if name.casefold() in names or digest in hashes:
            raise ValueError(f"Duplicate name or content: {name!r}")
        names.add(name.casefold()); hashes.add(digest)
        try:
            with fits.open(io.BytesIO(raw), memmap=False, lazy_load_hdus=True,
                           do_not_scale_image_data=True, ignore_missing_end=False) as hd:
                h = hd[0].header
                nx, ny = int(h.get("NAXIS1",0)), int(h.get("NAXIS2",0))
                bitpix = int(h.get("BITPIX",0))
                if (h.get("NAXIS")!=2 or nx<=0 or ny<=0 or nx*ny>MAX_PIXELS
                        or bitpix not in (8,16,32,-32,-64) or nx*ny*abs(bitpix)//8 > len(raw)
                        or not h.get("SIMPLE")):
                    raise ValueError("Requires a bounded 2-D primary image.")
                # Limit to simple primary image to avoid compressed-image/cube ambiguity.
                if len(hd) != 1:
                    raise ValueError("Only single-HDU primary images are supported.")
                hd.verify("exception")
                if str(h.get("TIMESYS","UTC")).strip().upper() != "UTC":
                    raise ValueError("DATE-OBS must be UTC, not another time scale.")
                date = str(h["DATE-OBS"])
                if "T" not in date:
                    raise ValueError("DATE-OBS must contain UTC date and time.")
                exp = float(h["EXPTIME"])
                if not 0 < exp <= 3600 or not math.isfinite(exp):
                    raise ValueError("Invalid exposure duration.")
                t = Time(date, format="isot", scale="utc") + TimeDelta(exp/2, format="sec")
                if not np.isfinite(t.jd):
                    raise ValueError("Non-finite timestamp.")
                if shape not in (None,(ny,nx)):
                    raise ValueError("Image dimensions differ.")
                shape = (ny,nx)
        except Exception as e:
            raise ValueError(f"{name!r}: {e}") from e
        records.append((t, name, raw, digest, exp))
    records.sort(key=lambda x:x[0].jd)
    if np.any(np.diff([r[0].jd for r in records]) <= 0):
        raise ValueError("Duplicate or non-increasing exposure midpoints.")
    return records

def read_image(raw):
    with fits.open(io.BytesIO(raw), memmap=False, lazy_load_hdus=True) as hd:
        data = np.asarray(hd[0].data, dtype=np.float64)
    if data.ndim != 2 or not np.isfinite(data).all():
        raise ValueError("Non-finite pixels or invalid image.")
    return data

def measure(image, position, c):
    x,y=position
    half=c.centroid_search_px
    ix,iy=round(x),round(y)
    if ix-half<0 or iy-half<0 or ix+half>=image.shape[1] or iy+half>=image.shape[0]:
        raise ValueError("Centroid search leaves image.")
    patch=image[iy-half:iy+half+1,ix-half:ix+half+1]
    peak=np.unravel_index(np.argmax(patch),patch.shape)
    if min(peak)<1 or max(peak)>2*half-1:
        raise ValueError("Star drift exceeds tracking window.")
    w=np.maximum(patch-np.median(patch),0)
    if w.sum()<=0: raise ValueError("No measurable source.")
    gy,gx=np.indices(patch.shape)
    cx=ix-half+float((gx*w).sum()/w.sum()); cy=iy-half+float((gy*w).sum()/w.sum())
    radius=math.ceil(c.sky_outer_px)+1
    ix,iy=round(cx),round(cy)
    if ix-radius<0 or iy-radius<0 or ix+radius>=image.shape[1] or iy+radius>=image.shape[0]:
        raise ValueError("Aperture/annulus leaves image.")
    cut=image[iy-radius:iy+radius+1,ix-radius:ix+radius+1]
    gy,gx=np.indices(cut.shape); r2=(gx+ix-radius-cx)**2+(gy+iy-radius-cy)**2
    src=cut[r2<=c.aperture_px**2]
    sky=cut[(r2>=c.sky_inner_px**2)&(r2<=c.sky_outer_px**2)]
    if np.max(src)>=c.linearity_limit_adu: raise ValueError("Core exceeds detector linearity limit.")
    m=np.median(sky); sigma=max(1.4826*np.median(np.abs(sky-m)),1e-9)
    sky=sky[np.abs(sky-m)<=4*sigma]
    if len(sky)<20: raise ValueError("Too few usable sky pixels.")
    background=float(np.median(sky))
    flux=float(src.sum()-len(src)*background)
    # ADU variance: source Poisson + measured sky scatter, including sky estimate.
    var=max(flux,0)/c.gain_e_per_adu + len(src)*max(sigma**2,(c.read_noise_e/c.gain_e_per_adu)**2)*(1+math.pi*len(src)/(2*len(sky)))
    if flux<=0 or var<=0: raise ValueError("Non-positive source flux/variance.")
    return flux,var,(cx,cy)

def _write_csv(headers,rows):
    out=io.StringIO(); w=csv.writer(out); w.writerow(headers);w.writerows(rows)
    return out.getvalue().encode()

def _json(obj): return json.dumps(obj,indent=2,allow_nan=False).encode()

def analyze(uploads, c: Config, *, bootstraps=BOOTSTRAPS, progress=None):
    c.validate()
    if not 20<=bootstraps<=300: raise ValueError("Bootstrap count must be 20–300.")
    records=validate_uploads(uploads)
    iers.conf.auto_download=False
    loc=EarthLocation.from_geodetic(c.longitude_deg*u.deg,c.latitude_deg*u.deg,c.elevation_m*u.m)
    target=SkyCoord(c.ra_deg*u.deg,c.dec_deg*u.deg,frame="icrs")
    t=Time([r[0].jd1 for r in records],[r[0].jd2 for r in records],format="jd",scale="utc",location=loc)
    # Fail on degraded astrometry rather than silently accept a fallback.
    import warnings
    from astropy.utils.iers import IERSWarning
    with warnings.catch_warnings():
        warnings.simplefilter("error", IERSWarning)
        bjd=(t.tdb+t.light_travel_time(target,kind="barycentric")).jd
    positions=c.positions; flux=[]; err=[]; ctr=[]; all_counts=[]
    for i,(_,name,raw,_,exp) in enumerate(records):
        try:
            image=read_image(raw)
            measurements=[measure(image,p,c) for p in positions]
            positions=tuple(x[2] for x in measurements)
            v=np.array([x[0] for x in measurements]); vari=np.array([x[1] for x in measurements])
            comp=v[1:].sum()
            ratio=v[0]/comp
            flux.append(ratio);err.append(ratio*np.sqrt(vari[0]/v[0]**2+vari[1:].sum()/comp**2))
            ctr.append(positions[0]); all_counts.append(v)
        except Exception as e:
            raise ValueError(f"Frame {name!r}: {e}") from e
        if progress: progress((i+1)/len(records)*0.65)
    flux=np.array(flux);err=np.array(err); exp=np.array([r[4] for r in records])
    x=bjd-c.expected_tc_bjd_tdb
    if np.ptp(x)>=c.period_days/2 or not x.min()<0<x.max():
        raise ValueError("Expected one observed transit near the supplied midpoint.")
    scale=np.median(flux); y=flux/scale; dy=err/scale
    p=batman.TransitParams();p.t0=0;p.per=c.period_days;p.rp=c.initial_rp;p.a=c.a_over_rstar;p.inc=c.inclination_deg
    p.ecc=0.;p.w=90.;p.u=[c.limb_u1,c.limb_u2];p.limb_dark="quadratic"
    # Integrate each exposure at seven mid-subintervals (incl. differing exposure lengths).
    sub=x[:,None]+exp[:,None]/86400*((np.arange(7)+.5)/7-.5)
    model=batman.TransitModel(p,sub.ravel())
    span=float(np.ptp(x)); z=x/span
    def curve(q):
        p.rp=float(q[0]);p.t0=float(q[1])
        return model.light_curve(p).reshape(-1,7).mean(axis=1)*(q[2]+q[3]*z)
    window=c.tc_window_minutes/1440
    low=[0.0001,-window,0.5,-0.5];high=[0.35,window,1.5,0.5]
    initial=np.array([c.initial_rp,0.,1.,0.])
    def solve(yy, start):
        r=least_squares(lambda q:(yy-curve(q))/dy,start,bounds=(low,high),max_nfev=600)
        if not r.success: raise ValueError("Transit fit failed.")
        return r
    fit=solve(y,initial); q=fit.x; pred=curve(q)
    p.rp=q[0];p.t0=q[1]
    shape=model.light_curve(p).reshape(-1,7).mean(axis=1)
    inside=shape<1-1e-7; before=(x<q[1])&~inside; after=(x>q[1])&~inside
    if min(before.sum(),after.sum(),inside.sum())<3:
        raise ValueError("Insufficient coverage: require at least 3 in-transit and 3 baseline exposures on each side.")
    residual=y-pred; chi=float(np.sum((residual/dy)**2)); n=len(y)
    null=np.column_stack((np.ones(n),z))
    nullq=np.linalg.lstsq(null/dy[:,None],y/dy,rcond=None)[0]
    nullchi=float(np.sum(((y-null@nullq)/dy)**2))
    delta_bic=chi-nullchi+2*math.log(n)
    rng=np.random.default_rng(314159); samples=[]; block=max(2,round(n**(1/3)))
    whitened=residual/dy
    for k in range(bootstraps):
        idx=np.concatenate([(a+np.arange(block))%n for a in rng.integers(0,n,math.ceil(n/block))])[:n]
        try:
            b=solve(pred+whitened[idx]*dy,q).x
            samples.append((float(b[0]**2),float(c.expected_tc_bjd_tdb+b[1])))
        except ValueError: pass
        if progress: progress(.65+.35*(k+1)/bootstraps)
    if len(samples)<0.9*bootstraps: raise ValueError("Too many resampled fits failed.")
    at_bound=bool(np.any(np.isclose(q,low,atol=1e-6,rtol=0)) or np.any(np.isclose(q,high,atol=1e-6,rtol=0)))
    intervals=np.percentile(samples,[16,50,84],axis=0).tolist()
    summary={"target":c.target,"frames":n,"area_ratio_fraction":float(q[0]**2),
        "tc_bjd_tdb":float(c.expected_tc_bjd_tdb+q[1]),"rms_ppt":float(np.std(residual)*1000),
        "chi2":chi,"delta_bic_transit_minus_baseline":delta_bic,
        "conditional_intervals_percentiles_16_50_84":{"area_ratio_fraction":[v[0] for v in intervals],"tc_bjd_tdb":[v[1] for v in intervals]},
        "bootstrap_successes":len(samples),"bootstrap_requested":bootstraps,"block_length_exposures":block,
        "at_parameter_bound":at_bound,"baseline_before":int(before.sum()),"baseline_after":int(after.sum()),"in_transit":int(inside.sum()),
        "interpretation":"Transit model favored over linear baseline" if delta_bic<-10 and not at_bound else "No strong transit-model preference or boundary solution",
        "limitations":["Calibrated, same-field single-HDU terrestrial CCD observations only.",
          "Period, geometry, limb darkening and circular orbit are user-supplied and fixed; intervals are conditional.",
          "Pixel-center aperture approximation, local centroid tracking and fixed comparison ensemble; blends, color trends and calibration not corrected.",
          "UTC DATE-OBS must denote exposure start; supplied site/sky coordinates are trusted.",
          "BIC is a relative model comparison, not an independent detection or false-alarm probability. Noise estimates may omit systematics."]}
    counts=np.array(all_counts); 
    fig=Figure(figsize=(8,6));ax, rax=fig.subplots(2,1,sharex=True,gridspec_kw={"height_ratios":[3,1]})
    ax.errorbar(x*24,y,yerr=dy,fmt=".",alpha=.65);ax.plot(x*24,pred,color="#e28c35")
    ax.set_ylabel("Normalized differential flux");rax.plot(x*24,residual*1000,".");rax.axhline(0,color="gray");rax.set_ylabel("Residual (ppt)");rax.set_xlabel("Hours from supplied ephemeris");fig.tight_layout()
    png=io.BytesIO();fig.savefig(png,format="png",dpi=150)
    products={"fit.json":_json(summary),"lightcurve.png":png.getvalue(),
      "photometry.csv":_write_csv(["filename","sha256","bjd_tdb","exptime_s","relative_flux","flux_error","model_flux","residual","target_x","target_y","target_adu",*[f"comparison_{j}_adu" for j in range(1,counts.shape[1])]],[(r[1],r[3],bjd[i],r[4],y[i],dy[i],pred[i],residual[i],*ctr[i],*counts[i]) for i,r in enumerate(records)]),
      "bootstrap.csv":_write_csv(["area_ratio_fraction","tc_bjd_tdb"],samples),
      "config.json":_json(asdict(c))}
    products["manifest.json"]=_json({"status":"complete","workflow":"FORGE Transit Photometry alpha 0.1","python":platform.python_version(),"platform":platform.platform(),"dependencies":{n:version(n) for n in ("astropy","astropy-iers-data","numpy","scipy","matplotlib","batman-package")},"engine_sha256":sha(Path(__file__).read_bytes()),"inputs":[{"filename":r[1],"sha256":r[3]} for r in records],"products":[{"filename":k,"sha256":sha(v)} for k,v in products.items()],"seed":314159})
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as zipf:
        for k,v in products.items():zipf.writestr(k,v)
    return summary,products,out.getvalue()
