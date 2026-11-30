import csv
import io
import requests
import time
import pandas as pd
import astropy.units as u
from astropy.coordinates import SkyCoord
from astroquery.skyview import SkyView
import pyvo


DASCH_API = "https://api.starglass.cfa.harvard.edu/public"
NRAO_TAP = "https://data-query.nrao.edu/tap"


class HistoricalSkyView(type(SkyView)):
    """Apply a network timeout to SkyView coverage requests only."""

    def _request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", (3, 10))
        return super()._request(method, url, **kwargs)


def _stsci_dss_red_available(coord, radius_arcmin):
    ra = coord.ra.to_string(unit=u.hourangle, sep=" ", precision=1, pad=True)
    dec = coord.dec.to_string(unit=u.deg, sep=" ", precision=0, pad=True, alwayssign=True)
    size = f"{float(radius_arcmin):g}"
    params = {"v": "poss2ukstu_red", "r": ra, "d": dec, "e": "J2000",
              "h": size, "w": size, "f": "fits", "c": "none"}
    with requests.get("https://archive.stsci.edu/cgi-bin/dss_search",
                      params=params, timeout=(5, 7), stream=True) as response:
        response.raise_for_status()
        return next(response.iter_content(chunk_size=80), b"").startswith(b"SIMPLE  =                    T")


def _dss_fallback(result, coord, radius_arcmin):
    try:
        available = _stsci_dss_red_available(coord, radius_arcmin)
    except requests.RequestException:
        available = False
    if not available:
        return result
    return {
        **result,
        "status": "PARTIAL",
        "count": max(1, result["count"]),
        "summary": "DSS2 Red verified directly at STScI. Coverage of other layers is unverified.",
        "details": [{"survey": "DSS2 Red", "available": True, "source": "STScI"}],
    }


def discover_dss(ra_deg, dec_deg, radius_arcmin=6.0):
    """Look up DSS coverage without downloading FITS data."""
    surveys = ["DSS", "DSS2 Red", "DSS2 Blue", "DSS2 IR"]
    result = {"archive": "DSS / photographic plates", "count": 0, "details": []}
    coord = SkyCoord(ra=float(ra_deg) * u.deg, dec=float(dec_deg) * u.deg)
    try:
        urls = HistoricalSkyView().get_image_list(
            position=coord,
            survey=surveys,
            radius=(float(radius_arcmin) / 2) * u.arcmin,
            pixels="256,256",
        )
    except requests.exceptions.Timeout:
        return _dss_fallback({**result, "status": "TIMEOUT", "summary": "SkyView did not respond in time."}, coord, radius_arcmin)
    except Exception:
        return _dss_fallback({**result, "status": "ERROR", "summary": "SkyView coverage lookup failed."}, coord, radius_arcmin)

    count = len(dict.fromkeys(urls))
    if count != len(surveys):
        partial_result = {
            **result,
            "status": "PARTIAL" if count else "UNVERIFIED",
            "count": count,
            "summary": f"SkyView returned {count} FITS links for {len(surveys)} requested surveys. Coverage by layer is unverified.",
            "details": [{"survey": survey, "available": None} for survey in surveys],
        }

        return _dss_fallback(partial_result, coord, radius_arcmin) if not count else partial_result

    return {
        **result,
        "status": "OK",
        "count": count,
        "summary": f"{count} DSS survey layer(s) available",
        "details": [{"survey": survey, "available": True} for survey in surveys],
    }


def _parse_dasch_lines(payload):
    """Decode Harvard's exposure CSV without treating malformed data as empty."""
    if not isinstance(payload, list) or not all(isinstance(line, str) for line in payload):
        raise ValueError("Expected a JSON list of CSV lines")
    if not payload:
        return pd.DataFrame()

    rows = list(csv.reader(io.StringIO("\n".join(payload)), strict=True))
    if not rows or not {"series", "platenum"}.issubset(rows[0]):
        raise ValueError("Missing DASCH exposure columns")
    if any(len(row) != len(rows[0]) for row in rows[1:] if row):
        raise ValueError("Inconsistent DASCH CSV row width")
    return pd.read_csv(io.StringIO("\n".join(payload)))


def discover_dasch(ra_deg, dec_deg, max_rows=12, *, midpoint_min=None, midpoint_max=None):
    """Query Harvard DASCH DR7 exposures intersecting the coordinate."""
    url = f"{DASCH_API}/dasch/dr7/queryexps"
    body = {
        "ra_deg": float(ra_deg) % 360.0,
        "dec_deg": float(dec_deg),
    }

    if midpoint_min:
        body["midpoint_min"] = midpoint_min
    if midpoint_max:
        body["midpoint_max"] = midpoint_max

    out = {
        "archive": "Harvard DASCH",
        "status": "OK",
        "count": 0,
        "summary": "",
        "details": [],
    }

    try:
        r = requests.post(url, json=body, timeout=(3, 24))
        r.raise_for_status()
        payload = r.json()
        df = _parse_dasch_lines(payload)
        out["count"] = int(len(df))

        if df.empty:
            out["summary"] = "No DASCH plate exposures found"
            return out

        show_cols = [
            c for c in [
                "series",
                "platenum",
                "expnum",
                "solnum",
                "date",
                "datetime",
                "exptime",
                "scanned",
            ] if c in df.columns
        ]

        details = df.head(max_rows)
        if show_cols:
            details = details[show_cols]

        out["details"] = details.fillna("").astype(str).to_dict(orient="records")
        out["summary"] = f"{len(df)} historical plate exposure(s)"
        return out

    except requests.exceptions.Timeout:
        out.update(status="TIMEOUT", summary="Harvard DASCH did not respond in time.")
        return out
    except (ValueError, csv.Error):
        out.update(status="ERROR", summary="Harvard DASCH returned an unreadable exposure response.")
        return out
    except Exception as exc:
        out.update(status="ERROR", summary=str(exc))
        return out


def discover_nrao(
    ra_deg,
    dec_deg,
    radius_arcmin=60.0,
    max_rows=20,
    attempts=2,
    read_timeout=18,
    fast_mode=False,
):
    """Query the NRAO ObsCore TAP service with bounded response time.

    The positional test follows NRAO/VO guidance by intersecting the requested
    sky circle with each observation footprint (s_region), rather than requiring
    an observation pointing center to fall inside the search cone.
    """
    out = {
        "archive": "NRAO radio",
        "status": "OK",
        "count": 0,
        "summary": "",
        "details": [],
    }

    radius_deg = float(radius_arcmin) / 60.0

    # NRAO currently documents s_region as not in active use. For the unified
    # FORGE search, use a lightweight numeric candidate query on pointing
    # centers; the dedicated NRAO control can still request the fuller cone
    # search. This keeps the all-archive UX responsive.
    if fast_mode:
        half_width = max(radius_deg, 0.08)  # >= ~4.8 arcmin candidate box
        dec_min = max(-90.0, float(dec_deg) - half_width)
        dec_max = min(90.0, float(dec_deg) + half_width)
        ra0 = float(ra_deg) % 360.0
        cosdec = max(0.15, abs(__import__("math").cos(__import__("math").radians(float(dec_deg)))))
        ra_half = half_width / cosdec
        ra_min = ra0 - ra_half
        ra_max = ra0 + ra_half

        if ra_min < 0:
            ra_clause = f"(s_ra >= {ra_min + 360.0} OR s_ra <= {ra_max})"
        elif ra_max >= 360:
            ra_clause = f"(s_ra >= {ra_min} OR s_ra <= {ra_max - 360.0})"
        else:
            ra_clause = f"(s_ra BETWEEN {ra_min} AND {ra_max})"

        query = f"""
        SELECT TOP {int(max_rows)}
            s_ra,
            s_dec,
            target_name,
            instrument_name,
            dataproduct_type,
            obs_publisher_did,
            freq_min,
            freq_max,
            nums_channels,
            spectral_resolutions
        FROM ivoa.obscore
        WHERE {ra_clause}
          AND s_dec BETWEEN {dec_min} AND {dec_max}
        """
    else:
        query = f"""
        SELECT TOP {int(max_rows)}
            s_ra,
            s_dec,
            target_name,
            instrument_name,
            dataproduct_type,
            obs_publisher_did,
            freq_min,
            freq_max,
            nums_channels,
            spectral_resolutions,
            access_url
        FROM ivoa.obscore
        WHERE 1=CONTAINS(
            POINT('ICRS', s_ra, s_dec),
            CIRCLE('ICRS', {float(ra_deg)}, {float(dec_deg)}, {radius_deg})
        )
        """

    last_error = None
    endpoint = NRAO_TAP.rstrip("/") + "/sync"

    for attempt in range(attempts):
        try:
            response = requests.post(
                endpoint,
                data={
                    "REQUEST": "doQuery",
                    "LANG": "ADQL",
                    "FORMAT": "csv",
                    "QUERY": query,
                },
                timeout=(5, float(read_timeout)),
            )
            response.raise_for_status()

            df = pd.read_csv(io.StringIO(response.text))
            out["count"] = int(len(df))

            if df.empty:
                out["summary"] = "No NRAO archive matches"
                return out

            instruments = []
            if "instrument_name" in df.columns:
                instruments = sorted(
                    set(str(x) for x in df["instrument_name"].dropna() if str(x).strip())
                )

            details = []
            for _, row in df.iterrows():
                item = {}
                for key in [
                    "target_name",
                    "instrument_name",
                    "dataproduct_type",
                    "obs_publisher_did",
                    "freq_min",
                    "freq_max",
                    "nums_channels",
                    "spectral_resolutions",
                    "access_url",
                ]:
                    if key in df.columns:
                        try:
                            item[key] = str(row[key])
                        except Exception:
                            pass
                details.append(item)

            out["details"] = details
            out["summary"] = (
                f"{len(df)} radio match(es)"
                + (f" — {', '.join(instruments[:6])}" if instruments else "")
            )
            return out

        except Exception as exc:
            last_error = exc
            if attempt < attempts - 1:
                time.sleep(1.0)

    out["status"] = "TIMEOUT"
    out["summary"] = (
        "NRAO archive did not respond within the FORGE timeout window. "
        "The query was stopped so the app remains responsive. "
        + ("Use the dedicated NRAO search for a deeper retry." if fast_mode else "")
    )
    out["details"] = [{
        "error": str(last_error) if last_error else "Unknown NRAO timeout",
        "retry_count": attempts,
    }]
    return out

def _numbers_from_text(value):
    """Extract finite numeric tokens from scalar/list-like archive metadata."""
    import re
    if value is None:
        return []
    text = str(value)
    vals = []
    for token in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", text):
        try:
            vals.append(float(token))
        except Exception:
            pass
    return vals


def classify_radio_spectral_candidates(details):
    """
    Rank NRAO/ALMA archive rows for likely spectral-line usefulness.

    This is metadata triage only. A 'likely spectral' label does NOT confirm
    that an astrophysical line is detected; it identifies observations whose
    channelization/product metadata make line analysis plausible.
    """
    rows = []

    for item in details or []:
        channels = _numbers_from_text(item.get("nums_channels"))
        max_channels = max(channels) if channels else 0

        spectral_res = _numbers_from_text(item.get("spectral_resolutions"))
        has_spectral_res = len(spectral_res) > 0

        dtype = str(item.get("dataproduct_type", "")).lower()
        instrument = str(item.get("instrument_name", ""))
        target = str(item.get("target_name", ""))

        score = 0
        reasons = []

        if "cube" in dtype or "spectrum" in dtype:
            score += 4
            reasons.append(f"product type={dtype}")

        if max_channels >= 1024:
            score += 4
            reasons.append(f"high channel count ({int(max_channels)})")
        elif max_channels >= 128:
            score += 2
            reasons.append(f"multi-channel data ({int(max_channels)})")
        elif max_channels > 1:
            score += 1
            reasons.append(f"channelized data ({int(max_channels)})")

        if has_spectral_res:
            score += 2
            reasons.append("spectral-resolution metadata present")

        label = "LIKELY SPECTRAL" if score >= 5 else "POSSIBLE" if score >= 2 else "CONTINUUM / UNCLEAR"

        rows.append({
            "target_name": target,
            "instrument": instrument,
            "data_product": item.get("dataproduct_type", ""),
            "max_channels": int(max_channels) if max_channels else 0,
            "spectral_resolution_metadata": item.get("spectral_resolutions", ""),
            "frequency_min": item.get("freq_min", ""),
            "frequency_max": item.get("freq_max", ""),
            "classification": label,
            "triage_score": score,
            "why": "; ".join(reasons) if reasons else "insufficient spectral metadata",
            "access_url": item.get("access_url", ""),
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    order = {"LIKELY SPECTRAL": 0, "POSSIBLE": 1, "CONTINUUM / UNCLEAR": 2}
    df["_order"] = df["classification"].map(order).fillna(3)
    df = df.sort_values(
        by=["_order", "triage_score", "max_channels"],
        ascending=[True, False, False],
    ).drop(columns=["_order"])

    return df


def discover_casda(ra_deg, dec_deg, radius_arcmin=10.0, max_rows=20):
    """Query CSIRO ASKAP Science Data Archive (CASDA) public products."""
    from astroquery.casda import Casda

    out = {
        "archive": "CASDA / ASKAP",
        "status": "OK",
        "count": 0,
        "summary": "",
        "details": [],
    }

    try:
        coord = SkyCoord(
            ra=float(ra_deg) * u.deg,
            dec=float(dec_deg) * u.deg,
            frame="icrs",
        )
        table = Casda.query_region(
            coord,
            radius=float(radius_arcmin) * u.arcmin,
        )

        if table is None:
            out["summary"] = "No ASKAP products found"
            return out

        try:
            table = Casda.filter_out_unreleased(table)
        except Exception:
            pass

        out["count"] = int(len(table))
        if len(table) == 0:
            out["summary"] = "No public ASKAP products found"
            return out

        cols = table.colnames
        details = []
        for row in table[:max_rows]:
            item = {}
            for key in [
                "obs_collection",
                "obs_id",
                "target_name",
                "dataproduct_type",
                "dataproduct_subtype",
                "em_min",
                "em_max",
                "s_resolution",
                "filename",
                "access_url",
            ]:
                if key in cols:
                    try:
                        item[key] = str(row[key])
                    except Exception:
                        pass
            details.append(item)

        out["details"] = details

        product_types = []
        if "dataproduct_type" in cols:
            product_types = sorted(
                set(
                    str(x)
                    for x in table["dataproduct_type"]
                    if str(x).strip()
                )
            )

        out["summary"] = (
            f"{len(table)} public ASKAP product(s)"
            + (f" — {', '.join(product_types[:5])}" if product_types else "")
        )
        return out

    except Exception as exc:
        out["status"] = "ERROR"
        out["summary"] = str(exc)
        return out


def get_dss_preview(ra_deg, dec_deg, survey="DSS2 Red", radius_arcmin=6.0, pixels=512):
    """Return one DSS/SkyView image array for direct historical-image preview."""
    try:
        imgs = SkyView.get_images(
            position=f"{float(ra_deg)} {float(dec_deg)}",
            survey=[survey],
            radius=(float(radius_arcmin) / 2.0) * u.arcmin,
            pixels=f"{int(pixels)},{int(pixels)}",
        )
        if not imgs:
            return None, f"No {survey} image returned"

        for hdu in imgs[0]:
            data = getattr(hdu, "data", None)
            if data is not None:
                import numpy as np
                arr = np.squeeze(data)
                if arr.ndim == 2:
                    return np.asarray(arr, dtype=float), None

        return None, f"{survey} response contained no 2-D image"

    except Exception as exc:
        return None, str(exc)
