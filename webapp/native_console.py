"""Server-rendered FORGE archive explorer."""
import math

from flask import Flask, render_template, request, url_for

from archive_discovery import discover_archives
from field_brief import brief_markdown, build_share_payload, decode_brief_payload, encode_brief_payload
from name_resolver import resolve_object_name

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4096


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
        result = resolve_object_name(name)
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

    _, results = discover_archives(ra, dec, radius)
    name = name or f"RA {ra:.6f}°, Dec {dec:.6f}°"
    token = encode_brief_payload(build_share_payload(name, ra, dec, results))
    return show(form, results=results, share_url=url_for("console", brief=token))
