from concurrent.futures import ThreadPoolExecutor
import re

import pandas as pd
import requests
import astropy.units as u
from astropy.coordinates import SkyCoord

from astroquery.mast import Observations
from astroquery.sdss import SDSS
from astroquery.alma import Alma


def _safe_len(table):
    try:
        return len(table) if table is not None else 0
    except Exception:
        return 0


def discover_mast(coord, radius):
    out = {
        "archive": "MAST",
        "status": "OK",
        "count": 0,
        "summary": "",
        "details": [],
    }
    try:
        table = Observations.query_region(coord, radius=radius)
        out["count"] = _safe_len(table)

        if out["count"] > 0:
            cols = table.colnames
            mission_col = "obs_collection" if "obs_collection" in cols else None
            inst_col = "instrument_name" if "instrument_name" in cols else None
            dtype_col = "dataproduct_type" if "dataproduct_type" in cols else None

            missions = []
            if mission_col:
                vc = pd.Series([str(x) for x in table[mission_col]]).value_counts()
                missions = [{"mission": k, "count": int(v)} for k, v in vc.head(12).items()]

            out["details"] = missions
            out["summary"] = ", ".join(
                f"{x['mission']} ({x['count']})" for x in missions[:6]
            ) or f"{out['count']} observations"
        else:
            out["summary"] = "No matching observations"
    except Exception as exc:
        out.update(status="ERROR", summary=str(exc))
    return out


def discover_sdss_spectra(coord, radius):
    out = {
        "archive": "SDSS spectroscopy",
        "status": "OK",
        "count": 0,
        "summary": "",
        "details": [],
    }
    try:
        table = SDSS.query_region(coord, radius=radius, spectro=True)
        out["count"] = _safe_len(table)

        if out["count"] > 0:
            cols = table.colnames
            rows = []
            for row in table[:10]:
                item = {}
                for key in ["ra", "dec", "plate", "mjd", "fiberID", "specobjid"]:
                    if key in cols:
                        try:
                            item[key] = str(row[key])
                        except Exception:
                            pass
                rows.append(item)
            out["details"] = rows
            out["summary"] = f"{out['count']} spectroscopic match(es)"
        else:
            out["summary"] = "No spectroscopic match"
    except Exception as exc:
        out.update(status="ERROR", summary=str(exc))
    return out


IRSA_CATALOGS = {"2MASS PSC": "fp_psc", "AllWISE": "allwise_p3as_psd"}
IRSA_GATOR_URL = "https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query"


def query_irsa_catalog(coord, radius, label):
    """Return the number of matches reported by the named IRSA catalog."""
    catalog = IRSA_CATALOGS[label]
    params = {
        "catalog": catalog,
        "spatial": "Cone",
        "objstr": f"{coord.icrs.ra.deg:.8f} {coord.icrs.dec.deg:.8f}",
        "radius": f"{radius.to_value(u.arcsec):g}",
        "radunits": "arcsec",
        "outfmt": 1,
    }
    try:
        response = requests.get(IRSA_GATOR_URL, params=params, timeout=(8, 12))
        response.raise_for_status()
        count = re.search(r"(?m)^\\RowsRetrieved[ \t]*=[ \t]*([0-9]+)[ \t]*\r?$", response.text)
        database = re.search(r"(?m)^\\DATABASE[ \t]*=[ \t]*(.+)$", response.text)
        if not count or not database or f"({catalog})" not in database.group(1):
            raise ValueError("Unexpected Gator response")
        return {"catalog": label, "status": "OK", "count": int(count.group(1))}
    except requests.Timeout:
        return {"catalog": label, "status": "TIMEOUT", "count": 0, "error": "IRSA timed out."}
    except (requests.RequestException, ValueError):
        return {"catalog": label, "status": "ERROR", "count": 0, "error": "IRSA catalog query failed."}


def discover_irsa(coord, radius):
    with ThreadPoolExecutor(max_workers=len(IRSA_CATALOGS)) as pool:
        details = list(pool.map(lambda label: query_irsa_catalog(coord, radius, label), IRSA_CATALOGS))
    statuses = {row["status"] for row in details}
    status = statuses.pop() if len(statuses) == 1 else "PARTIAL" if "OK" in statuses else "ERROR"
    summary = ", ".join(
        f'{row["catalog"]} ({row["count"] if row["status"] == "OK" else row["status"]})'
        for row in details
    )
    return {
        "archive": "IRSA", "status": status, "count": sum(row["count"] for row in details),
        "summary": summary, "details": details,
    }


def discover_alma(coord, radius):
    out = {
        "archive": "ALMA",
        "status": "OK",
        "count": 0,
        "summary": "",
        "details": [],
    }
    try:
        table = Alma.query_region(coord, radius=radius, public=True, science=True)
        out["count"] = _safe_len(table)

        if out["count"] > 0:
            cols = table.colnames
            rows = []
            for row in table[:10]:
                item = {}
                for key in [
                    "target_name",
                    "band_list",
                    "frequency_support",
                    "t_min",
                    "t_max",
                    "s_resolution",
                ]:
                    if key in cols:
                        try:
                            item[key] = str(row[key])
                        except Exception:
                            pass
                rows.append(item)
            out["details"] = rows
            out["summary"] = f"{out['count']} public science dataset(s)"
        else:
            out["summary"] = "No public science datasets"
    except Exception as exc:
        out.update(status="ERROR", summary=str(exc))
    return out


def discover_archives(ra_deg, dec_deg, radius_arcsec=30.0):
    coord = SkyCoord(ra=float(ra_deg) * u.deg, dec=float(dec_deg) * u.deg, frame="icrs")

    # Keep SDSS within its server cone-search limit.
    sdss_radius = min(float(radius_arcsec), 180.0) * u.arcsec
    radius = float(radius_arcsec) * u.arcsec

    results = [
        discover_mast(coord, radius),
        discover_sdss_spectra(coord, sdss_radius),
        discover_irsa(coord, radius),
        discover_alma(coord, radius),
    ]

    manifest = pd.DataFrame(
        [
            {
                "archive": x["archive"],
                "status": x["status"],
                "count": x["count"],
                "summary": x["summary"],
            }
            for x in results
        ]
    )

    return manifest, results


def get_mast_preview_products(
    ra_deg,
    dec_deg,
    radius_arcsec=30.0,
    max_observations=12,
    max_products=6,
):
    """Return a small set of public MAST quick-look image products."""
    coord = SkyCoord(
        ra=float(ra_deg) * u.deg,
        dec=float(dec_deg) * u.deg,
        frame="icrs",
    )
    radius = float(radius_arcsec) * u.arcsec

    obs = Observations.query_region(coord, radius=radius)
    if obs is None or len(obs) == 0:
        return []

    # Build a numeric priority array, then slice the Astropy table directly.
    priorities = []
    cols = obs.colnames

    for row in obs:
        score = 0
        try:
            collection = str(row["obs_collection"]) if "obs_collection" in cols else ""
            dtype = str(row["dataproduct_type"]) if "dataproduct_type" in cols else ""
            rights = str(row["dataRights"]) if "dataRights" in cols else ""

            if collection in {"JWST", "HST", "HLA", "HLSP"}:
                score += 10
            if dtype.lower() == "image":
                score += 5
            if rights.upper() == "PUBLIC":
                score += 2
        except Exception:
            pass

        priorities.append(score)

    import numpy as np

    order = np.argsort(np.asarray(priorities, dtype=float))[::-1]
    take = order[: min(max_observations, len(order))]

    selected = obs[take]

    products = Observations.get_product_list(selected)
    if products is None or len(products) == 0:
        return []

    out = []
    pcols = products.colnames

    for row in products:
        try:
            filename = str(row["productFilename"]) if "productFilename" in pcols else ""
            uri = str(row["dataURI"]) if "dataURI" in pcols else ""
            ptype = str(row["productType"]) if "productType" in pcols else ""
            description = str(row["description"]) if "description" in pcols else ""

            lower = filename.lower()
            if not lower.endswith((".jpg", ".jpeg", ".png")):
                continue
            if not uri:
                continue

            out.append(
                {
                    "filename": filename,
                    "dataURI": uri,
                    "productType": ptype,
                    "description": description,
                }
            )

            if len(out) >= max_products:
                break

        except Exception:
            continue

    return out


def get_mast_spectrum_products(ra_deg, dec_deg, radius_arcsec=30.0, max_observations=20, max_products=12):
    """Return candidate public MAST spectrum products near a coordinate."""
    coord = SkyCoord(
        ra=float(ra_deg) * u.deg,
        dec=float(dec_deg) * u.deg,
        frame="icrs",
    )
    radius = float(radius_arcsec) * u.arcsec

    obs = Observations.query_region(coord, radius=radius)
    if obs is None or len(obs) == 0:
        return []

    # Prefer observations explicitly described as spectra and major spectroscopic missions.
    scores = []
    cols = obs.colnames

    for row in obs:
        score = 0
        try:
            dtype = str(row["dataproduct_type"]).lower() if "dataproduct_type" in cols else ""
            collection = str(row["obs_collection"]) if "obs_collection" in cols else ""
            instrument = str(row["instrument_name"]) if "instrument_name" in cols else ""

            if "spectrum" in dtype:
                score += 20
            if collection in {"HST", "JWST", "IUE", "FUSE", "SDSS", "HLSP"}:
                score += 6
            if any(x in instrument.upper() for x in ["STIS", "COS", "NIRSPEC", "MIRI", "IUE", "FUSE"]):
                score += 6
        except Exception:
            pass
        scores.append(score)

    import numpy as np
    order = np.argsort(np.asarray(scores, dtype=float))[::-1]
    selected = obs[order[: min(max_observations, len(order))]]

    products = Observations.get_product_list(selected)
    if products is None or len(products) == 0:
        return []

    out = []
    pcols = products.colnames

    for row in products:
        try:
            filename = str(row["productFilename"]) if "productFilename" in pcols else ""
            uri = str(row["dataURI"]) if "dataURI" in pcols else ""
            ptype = str(row["productType"]) if "productType" in pcols else ""
            subtype = str(row["productSubGroupDescription"]) if "productSubGroupDescription" in pcols else ""
            desc = str(row["description"]) if "description" in pcols else ""

            low = " ".join([filename, ptype, subtype, desc]).lower()

            # Favor likely science spectra; ignore obvious previews and images.
            if not uri:
                continue
            if not filename.lower().endswith((".fits", ".fits.gz", ".fit")):
                continue
            if not any(k in low for k in ["spec", "x1d", "sx1", "mxlo", "spectrum", "spectra"]):
                continue

            item = {
                "filename": filename,
                "dataURI": uri,
                "productType": ptype,
                "productSubGroupDescription": subtype,
                "description": desc,
            }

            # include mission/instrument columns if present in product table
            for key in ["obs_collection", "instrument_name", "obs_id"]:
                if key in pcols:
                    try:
                        item[key] = str(row[key])
                    except Exception:
                        pass

            out.append(item)
            if len(out) >= max_products:
                break

        except Exception:
            continue

    return out
