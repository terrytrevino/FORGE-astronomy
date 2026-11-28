"""Draft controlled background sensitivity experiment. No candidate data embedded."""
import argparse
import os
import time
from pathlib import Path
import numpy as np
import pandas as pd
import batman
from astropy.io import fits
from scipy.optimize import minimize_scalar
from transitleastsquares import transitleastsquares

EXPOSURE = 29.4244 / 1440

def phase(t, epoch, period):
    return (t-epoch+period/2) % period-period/2

def model(t, period, epoch, radius):
    p = batman.TransitParams()
    p.t0, p.per, p.rp = epoch, period, radius
    p.a = 8*(period/3.7)**(2/3)
    p.inc = np.degrees(np.arccos(0.3/p.a))
    p.ecc, p.w = 0., 90.
    p.u, p.limb_dark = [0.4, 0.2], "quadratic"
    m = batman.TransitModel(p, np.ascontiguousarray(t),
                             supersample_factor=11, exp_time=EXPOSURE)
    return m.light_curve(p)

def depth(period, epoch, radius):
    return 1-model(np.array([epoch]), period, epoch, radius)[0]

def detrend(t, y, q, window=1.0):
    base = np.full(len(t), np.nan)
    for quarter in np.unique(q):
        idx = np.flatnonzero(q == quarter)
        for seg in np.split(idx, np.where(np.diff(t[idx]) > .5)[0]+1):
            if len(seg) < 15:
                continue
            s = pd.Series(y[seg], index=pd.to_timedelta(t[seg]-t[seg[0]], unit="D"))
            base[seg] = s.rolling(pd.Timedelta(days=window), center=True,
                                  min_periods=15).median().to_numpy()
    return np.divide(y, base, out=np.full(len(t), np.nan),
                     where=np.isfinite(base)&(base>0))

def fit_depth(t, y, err, period, epoch):
    # Fixed injection-family geometry. Robust radius-only fit.
    def objective(r):
        z = (y-model(t,period,epoch,r))/err
        return np.mean(2*(np.sqrt(1+z*z)-1))
    f = minimize_scalar(objective, bounds=(.0001,.15), method="bounded",
                        options={"xatol":1e-9})
    if not f.success:
        return np.nan
    return depth(period,epoch,f.x)*1e6

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--targets", nargs="+", type=int, required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.root
    out = root/"results/validation_009C"
    out.mkdir(parents=True, exist_ok=True)
    dest = out/"controlled_noise_summary.csv"
    if dest.exists():
        raise SystemExit("Existing results preserved. Rename output directory before rerunning.")
    ephem = pd.read_csv(root/"results/validation_008C/ephemeris_summary.csv")
    rng = np.random.default_rng(20261127)
    rows = []
    for kic in args.targets:
        row = ephem[(ephem.kic==kic)&(ephem.flux_column=="FLUX")].iloc[0]
        path = next((root/"data").glob(f"*kic-{kic:09d}*lc.fits"))
        with fits.open(path) as hdul:
            d = hdul["LIGHTCURVE_STITCHED"].data
            t,y,e = [np.array(d[c],float) for c in ["TIME","FLUX","FLUX_ERR"]]
            q = np.array(d["QUARTER"],int)
            quality = np.array(d["SAP_QUALITY"],int)
        good = (np.isfinite(t)&np.isfinite(y)&np.isfinite(e)&(y>0)&(e>0)&
                (quality==0)&(np.abs(phase(t,row.reference_epoch_bkjd,
                row.period_days))>row.duration_hours/24))
        t,y,e,q = [v[good] for v in (t,y,e,q)]
        order = np.argsort(t)
        t,y,e,q = [v[order] for v in (t,y,e,q)]
        for quarter in np.unique(q):
            idx = q==quarter
            scale = np.median(y[idx])
            y[idx] /= scale
            e[idx] /= scale
        residual = detrend(t,y,q)-1
        sigma = 1.4826*np.nanmedian(np.abs(residual-np.nanmedian(residual)))
        if not np.isfinite(sigma) or sigma<=0:
            raise RuntimeError("Invalid noise scale")
        z = rng.normal(size=len(t))
        red = z.copy()
        for i in range(1,len(t)):
            rho = np.exp(-(t[i]-t[i-1])/.25) if q[i]==q[i-1] else 0.
            red[i] = rho*red[i-1]+np.sqrt(max(0,1-rho*rho))*z[i]
        red = (red-red.mean())/red.std()
        backgrounds = {"flat":np.ones(len(t)), "white":1+sigma*z,
                       "correlated":1+sigma*red, "actual":y}
        base = {k:detrend(t,v,q) for k,v in backgrounds.items()}
        for period in [3.7,11.3]:
            epoch = float(t.min()+rng.uniform(0,period))
            for requested in [2000,4000]:
                r = np.sqrt(requested/1e6)
                for _ in range(8):
                    r *= np.sqrt(requested/1e6/depth(period,epoch,r))
                truth = depth(period,epoch,r)*1e6
                signal = model(t,period,epoch,r)
                injected = {k:detrend(t,v*signal,q) for k,v in backgrounds.items()}
                mask = np.ones(len(t),bool)
                for k in backgrounds:
                    mask &= (np.isfinite(base[k])&(base[k]>0)&
                             np.isfinite(injected[k])&(injected[k]>0))
                tt,ee = t[mask],e[mask]
                for name in backgrounds:
                    start = time.perf_counter()
                    yy = injected[name][mask]
                    # Paired ratio isolates the preprocessing response.
                    paired = yy/base[name][mask]
                    paired_depth = fit_depth(tt,paired,ee,period,epoch)
                    known_depth = fit_depth(tt,yy,ee,period,epoch)
                    print(f"KIC {kic} | {period} d | {requested} ppm | {name}",flush=True)
                    result = transitleastsquares(tt,yy,ee).power(
                        period_min=.5,period_max=50,oversampling_factor=3,
                        n_transits_min=3,use_threads=min(4,os.cpu_count() or 1),
                        show_progress_bar=True)
                    pp,ep = float(result.period),float(result.T0)
                    mid = epoch+np.rint((np.median(tt)-epoch)/period)*period
                    pred = ep+np.rint((mid-ep)/pp)*pp
                    # Use injected contact duration, not recovered width, for tolerances.
                    a = 8*(period/3.7)**(2/3)
                    dur = period/np.pi*np.arcsin(np.sqrt((1+r)**2-.3**2)/
                          np.sqrt(a*a-.3**2))
                    drift = abs(pp-period)*np.ptp(tt)/period
                    recovered = bool(drift<=dur/2 and abs(pred-mid)<=dur/2
                                     and float(result.SDE)>=7)
                    fitted = fit_depth(tt,yy,ee,pp,ep) if recovered else np.nan
                    rows.append(dict(kic=kic,background=name,period_days=period,
                        epoch_bkjd=epoch,true_depth_ppm=truth,noise_scale=sigma,
                        paired_depth_ppm=paired_depth,known_ephemeris_depth_ppm=known_depth,
                        tls_depth_ppm=(1-float(result.depth))*1e6,
                        recovered_ephemeris_depth_ppm=fitted,recovered_period_days=pp,
                        recovered_epoch_bkjd=ep,period_error_seconds=(pp-period)*86400,
                        epoch_error_minutes=(pred-mid)*1440,sde=float(result.SDE),
                        recovered=recovered,observations=len(tt),
                        runtime_seconds=time.perf_counter()-start))
                    pd.DataFrame(rows).to_csv(dest,index=False)
                    print(f"Paired: {paired_depth:.2f} | Known: {known_depth:.2f} | "
                          f"TLS: {rows[-1]['tls_depth_ppm']:.2f} | Refit: {fitted:.2f} ppm",
                          flush=True)
    print(pd.DataFrame(rows).groupby("background")[
        ["paired_depth_ppm","known_ephemeris_depth_ppm","tls_depth_ppm",
         "recovered_ephemeris_depth_ppm"]].count())
    print("EXPERIMENT 009C COMPLETE")

if __name__=="__main__":
    main()
