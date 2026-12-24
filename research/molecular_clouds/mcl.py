"""FORGE MCL pilot: archive discovery and explicitly masked moment diagnostics."""
from pathlib import Path
import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np

FIRS2 = "21h43m01.8s +66d03m27s"
CATALOG = "J/A+A/568/A65/table"


def hash_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def log_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")
    return path


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def firs2_spectrum(out):
    """Retrieve and validate the published 1-D table, not a spatial cube."""
    from astroquery.vizier import Vizier
    import astropy.units as u

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tables = Vizier(columns=["Freq", "Int"], row_limit=-1, timeout=60).get_catalogs(CATALOG)
    if len(tables) != 1:
        raise ValueError(f"Expected one catalog table; got {len(tables)}")
    t = tables[0]
    if len(t) != 1843 or not {"Freq", "Int"}.issubset(t.colnames):
        raise ValueError("Unexpected data structure; inspect archive response")
    f = t["Freq"].quantity.to_value(u.GHz)
    intensity = t["Int"].quantity.to_value(u.K)
    if not np.all(np.isfinite(f)) or not np.all(np.isfinite(intensity)):
        raise ValueError("Missing/non-finite spectral samples; inspect")
    if not (218.0 < f.min() < 218.1 and 221.6 < f.max() < 221.8):
        raise ValueError("Unexpected frequency coverage")
    path = out / "firs2_vizier_table.fits"
    t.write(path, overwrite=False)
    log_json(out / "firs2_manifest.json", {
        "status": "retrieved_catalog_table", "timestamp_utc": timestamp(),
        "catalog": CATALOG, "reference": "10.1051/0004-6361/201323074",
        "file": str(path), "sha256": hash_file(path), "rows": len(t),
        "frequency_GHz": [float(f.min()), float(f.max())],
        "product": "1-D published tabular spectrum; FITS serialized by FORGE",
        "units": {"frequency": "GHz", "intensity": "K"}
    })
    return f, intensity


def jcmt_inventory(out, center=FIRS2, radius_arcmin=10):
    """Coordinate search; returned records are candidates until footprint/product checks."""
    from astroquery.cadc import Cadc
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    coord = SkyCoord(center, frame="icrs")
    cadc = Cadc()
    result = cadc.query_region(coord, radius=radius_arcmin*u.arcmin, collection="JCMT")
    result.write(out / "jcmt_candidates.ecsv", overwrite=False)
    log_json(out / "jcmt_manifest.json", {
        "status": "candidate_metadata_only", "timestamp_utc": timestamp(),
        "archive": "CADC JCMT", "center_icrs_deg": [coord.ra.deg, coord.dec.deg],
        "radius_arcmin": radius_arcmin, "rows": len(result),
        "sha256": hash_file(out / "jcmt_candidates.ecsv"),
        "warning": "Inspect product type, observation ID, release date, WCS footprint, line and beam before downloading; zero rows do not prove no observations exist."
    })
    return result


def dataverse_inventory(out, doi):
    """List files, metadata, sizes and restrictions; no data-byte retrieval."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    query = urlencode({"persistentId": "doi:" + doi})
    url = "https://dataverse.harvard.edu/api/datasets/:persistentId/?" + query
    with urlopen(url, timeout=60) as resp:
        payload = json.load(resp)
    if payload.get("status") != "OK":
        raise ValueError("Dataverse metadata request not successful")
    version = payload["data"]["latestVersion"]
    files = []
    for item in version["files"]:
        f = item["dataFile"]
        files.append({
            "id": f["id"], "filename": f["filename"], "bytes": f.get("filesize"),
            "content_type": f.get("contentType"), "restricted": item.get("restricted"),
            "checksum": f.get("checksum"),
            "download_url": f"https://dataverse.harvard.edu/api/access/datafile/{f['id']}"
        })
    name = doi.split("/")[-1]
    log_json(out / f"dataverse_{name}.json", {
        "timestamp_utc": timestamp(), "query": url,
        "doi": doi, "version": [version.get("versionNumber"), version.get("versionMinorNumber")],
        "license": version.get("license"), "files": files,
        "status": "candidate_metadata_only"
    })
    return files


def channel_widths(velocity):
    """Channel widths in the same units as the monotonic channel-center coordinates."""
    v = np.asarray(velocity, dtype=float)
    if v.ndim != 1 or len(v) < 2 or not np.isfinite(v).all():
        raise ValueError("Need >=2 finite velocity channel centers")
    d = np.diff(v)
    if not (np.all(d > 0) or np.all(d < 0)):
        raise ValueError("Velocity axis must be strictly monotonic")
    edges = np.r_[v[0] - d[0]/2, (v[1:] + v[:-1])/2, v[-1] + d[-1]/2]
    return np.abs(np.diff(edges))


def masked_moments(data, velocity, mask):
    """Emission diagnostics for [velocity,y,x]; explicit independent mask required.

    Intensity input should be calibrated K and velocity km/s. m0 is signed integrated
    intensity (K km/s). For m1 and sigma, only positive selected weights are used;
    this convention can bias faint signals and is NOT a precision fit or abundance.
    All-masked pixels are NaN. An explicit mask prevents treating unobserved pixels as zero.
    """
    x = np.asarray(data, dtype=float)
    v = np.asarray(velocity, dtype=float)
    m = np.asarray(mask)
    if x.ndim != 3 or x.shape[0] != len(v) or m.shape != x.shape or m.dtype != bool:
        raise ValueError("Need cube [v,y,x], matching velocity axis, and boolean cube mask")
    dv = channel_widths(v)[:, None, None]
    valid = m & np.isfinite(x)
    signed = np.where(valid, x, 0) * dv
    m0 = np.where(valid.any(axis=0), signed.sum(axis=0), np.nan)
    w = np.where(valid & (x > 0), x, 0) * dv
    total = w.sum(axis=0)
    safe = np.where(total > 0, total, np.nan)
    m1 = (w * v[:, None, None]).sum(axis=0) / safe
    sigma = np.sqrt((w * (v[:, None, None] - m1)**2).sum(axis=0) / safe)
    return m0, m1, sigma


def fits_inventory(path):
    """Header-only inspection of local FITS; does not assume HDU or spectral frame."""
    from astropy.io import fits
    keys = ("NAXIS", "NAXIS1", "NAXIS2", "NAXIS3", "CTYPE1", "CTYPE2",
            "CTYPE3", "CUNIT1", "CUNIT2", "CUNIT3", "BUNIT", "BMAJ", "BMIN",
            "BPA", "RESTFRQ", "RESTFREQ", "SPECSYS", "VELREF", "OBJECT",
            "TELESCOP", "INSTRUME")
    with fits.open(path, memmap=True, lazy_load_hdus=True) as hdus:
        return [{"index": i, "name": h.name, "type": type(h).__name__,
                 **{key: h.header.get(key) for key in keys}} for i, h in enumerate(hdus)]
