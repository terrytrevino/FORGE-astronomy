"""Server-rendered FORGE archive explorer."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout, wait
import math
from datetime import date
from functools import partial
from threading import BoundedSemaphore

import astropy.units as u
from astropy.coordinates import SkyCoord

from flask import Flask, render_template, request, url_for

from archive_discovery import discover_alma, discover_irsa, discover_mast, discover_sdss_spectra
from field_brief import brief_markdown, build_share_payload, decode_brief_payload, encode_brief_payload
from name_resolver import resolve_object_name
from radio_historical import discover_casda, discover_dasch, discover_dss, discover_nrao
from spectroscopy import fetch_sdss_spectrum, spectrum_dataframe

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4096


ARCHIVE_DEADLINE_SECONDS = 15
ARCHIVE_WORKERS = 8
archive_executor = ThreadPoolExecutor(max_workers=ARCHIVE_WORKERS)
archive_slots = BoundedSemaphore(ARCHIVE_WORKERS)


def run_remote_query(query, *args):
    if not archive_slots.acquire(blocking=False):
        raise FutureTimeout
    future = archive_executor.submit(query, *args)
    future.add_done_callback(lambda _: archive_slots.release())
    try:
        return future.result(timeout=ARCHIVE_DEADLINE_SECONDS)
    except FutureTimeout:
        future.cancel()
        raise


def archive_status(archive, status, summary):
    return {"archive": archive, "status": status, "count": 0, "summary": summary}


def search_archives(ra, dec, radius_arcsec, action, *, midpoint_min=None, midpoint_max=None):
    coord = SkyCoord(ra=ra * u.deg, dec=dec * u.deg, frame="icrs")
    radius = radius_arcsec * u.arcsec
    queries = [
        ("MAST", partial(discover_mast, coord, radius)),
        ("SDSS spectroscopy", partial(discover_sdss_spectra, coord, min(radius, 180 * u.arcsec))),
        ("IRSA", partial(discover_irsa, coord, radius)),
        ("ALMA", partial(discover_alma, coord, radius)),
    ]
    if action == "historical":
        queries = [
            ("DSS / photographic plates", partial(discover_dss, ra, dec)),
            ("Harvard DASCH", partial(
                discover_dasch, ra, dec, max_rows=100 if midpoint_min or midpoint_max else 12,
                midpoint_min=midpoint_min, midpoint_max=midpoint_max,
            )),
        ]
    elif action == "radio":
        queries = [
            ("ASKAP / CASDA", partial(discover_casda, ra, dec)),
            ("NRAO", partial(discover_nrao, ra, dec, fast_mode=True)),
        ]
    pending = {}
    results = {}
    for archive, query in queries:
        if not archive_slots.acquire(blocking=False):
            results[archive] = archive_status(archive, "BUSY", "Archive workers are busy. Please retry.")
            continue
        future = archive_executor.submit(query)
        future.add_done_callback(lambda _: archive_slots.release())
        pending[future] = archive

    deadline = 30 if action == "historical" else ARCHIVE_DEADLINE_SECONDS
    done, remaining = wait(pending, timeout=deadline)
    for future in done:
        archive = pending[future]
        try:
            result = future.result()
            if result["status"] == "ERROR":
                app.logger.warning("%s query failed: %s", archive, result["summary"])
                result = archive_status(archive, "ERROR", "The archive query failed.")
            elif archive == "IRSA":
                failed = [item["catalog"] for item in result.get("details", []) if "error" in item]
                if failed:
                    status = "ERROR" if len(failed) == len(result["details"]) else "PARTIAL"
                    result = {**result, "status": status, "summary": (
                        f'{result["count"]} records returned. Unavailable catalogs: {", ".join(failed)}.'
                    )}
            results[archive] = result
        except Exception:
            app.logger.exception("Archive query failed for %s", archive)
            results[archive] = archive_status(archive, "ERROR", "The archive query failed.")
    for future in remaining:
        archive = pending[future]
        future.cancel()
        results[archive] = archive_status(archive, "TIMEOUT", "The archive did not respond within the search window.")
    return [results[archive] for archive, _ in queries]


def coordinates(ra, dec):
    ra, dec = float(ra), float(dec)
    if not (0 <= ra < 360 and -90 <= dec <= 90):
        raise ValueError("Enter RA from 0 to less than 360 and Dec from −90 to 90.")
    return ra, dec


def show(form=None, **context):
    return render_template("console.html", form=form or {}, **context)


@app.route("/", methods=["GET", "POST"])
def console():
    if request.method == "GET":
        token = request.args.get("brief")
        if token is None:
            return show()
        payload, error = decode_brief_payload(token, max_decoded_bytes=262144)
        if error:
            return show(error="This Field Brief link could not be read."), 400
        try:
            ra, dec = coordinates(payload["ra_deg"], payload["dec_deg"])
            brief = brief_markdown(
                payload["target_name"], ra, dec, payload.get("archives"),
                payload.get("analysis"), payload.get("spectrum"),
            )
        except (ValueError, TypeError, AttributeError, KeyError):
            return show(error="This Field Brief contains invalid data."), 400
        return show(brief=brief)

    form = request.form.to_dict()
    name = form.get("name", "").strip()
    if len(name) > 120:
        return show(form, error="Enter an object name of 120 characters or fewer."), 400

    if form.get("action") == "resolve":
        try:
            result = run_remote_query(resolve_object_name, name)
        except FutureTimeout:
            return show(form, error="Name resolution did not finish in time. Enter coordinates or retry."), 503
        if result["status"] != "OK":
            return show(form, error="Could not resolve this object name."), 422
        form.update(name=result["canonical_name"], ra=result["ra_deg"], dec=result["dec_deg"])
        return show(form, notice=f"Coordinates resolved via {result['resolver']}.")

    try:
        ra, dec = coordinates(form.get("ra", ""), form.get("dec", ""))
        radius = float(form.get("radius", "30"))
        if not math.isfinite(radius) or not 1 <= radius <= 600:
            raise ValueError
    except (TypeError, ValueError):
        return show(form, error="Enter decimal coordinates and a search radius of 1 to 600 arcseconds."), 400

    action = form.get("action", "search")
    if action == "sdss":
        try:
            wavelength, flux, metadata = run_remote_query(fetch_sdss_spectrum, ra, dec, radius)
        except FutureTimeout:
            return show(form, error="SDSS spectrum retrieval did not finish in time. Please retry."), 503
        except Exception:
            app.logger.exception("SDSS spectrum retrieval failed")
            return show(form, error="SDSS spectrum retrieval failed."), 502
        if wavelength is None or not len(wavelength):
            return show(form, error=metadata if isinstance(metadata, str) else "No usable spectrum samples."), 422
        csv = spectrum_dataframe(wavelength, flux).to_csv(index=False)
        return show(form, spectrum=metadata, sample_count=len(wavelength), spectrum_csv=csv)
    date_bounds = {}
    if action == "historical":
        try:
            for key in ("midpoint_min", "midpoint_max"):
                if form.get(key):
                    day = date.fromisoformat(form[key])
                    date_bounds[key] = f"{day.isoformat()}T00:00:00Z"
            if date_bounds.get("midpoint_min", "") >= date_bounds.get("midpoint_max", "9999"):
                raise ValueError
        except ValueError:
            return show(form, error="Enter valid DASCH dates with the end after the start."), 400
    results = search_archives(ra, dec, radius, action, **date_bounds)
    name = name or f"RA {ra:.6f}°, Dec {dec:.6f}°"
    token = encode_brief_payload(build_share_payload(name, ra, dec, results))
    return show(form, results=results, share_url=url_for("console", brief=token))
