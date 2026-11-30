"""Query real archives through FORGE and require positive results."""
from concurrent.futures import ThreadPoolExecutor, as_completed

import astropy.units as u
from astropy.coordinates import SkyCoord

from archive_discovery import query_irsa_catalog
from native_console import run_remote_query, search_archives
from spectroscopy import fetch_sdss_spectrum

ORION = (83.82208333, -5.39111111)
# Positive control from the astroquery SDSS spectroscopy tutorial.
SDSS_CONTROL = (2.02345833, 14.83980556)


def main():
    checks = [
        ("M42 discovery", ORION, 30, "search", {}, {"MAST", "ALMA"}),
        ("M42 radio", ORION, 30, "radio", {}, {"CASDA / ASKAP", "NRAO radio"}),
        ("M42 historical", ORION, 30, "historical", {
            "midpoint_min": "1895-01-01T00:00:00Z",
            "midpoint_max": "1896-01-01T00:00:00Z",
        }, {"DSS / photographic plates", "Harvard DASCH"}),
    ]
    # Run two searches at a time to stay within the console's upstream worker limit.
    failed = False
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {
            pool.submit(search_archives, *position, radius, action, **dates): (label, expected)
            for label, position, radius, action, dates, expected in checks
        }
        for future in as_completed(jobs):
            label, expected = jobs[future]
            rows = {row["archive"]: row for row in future.result()}
            for archive in sorted(expected):
                row = rows.get(archive, {})
                status, count = row.get("status", "MISSING"), row.get("count", 0)
                passed = status == "OK" and count > 0
                if archive == "DSS / photographic plates" and status == "PARTIAL":
                    passed = any(item.get("source") == "STScI" and item.get("available")
                                 for item in row.get("details", []))
                if archive == "Harvard DASCH":
                    passed = passed and any(
                        item.get("series", "").lower() == "a"
                        and item.get("platenum", "").lstrip("0") == "1271"
                        for item in row.get("details", [])
                    )
                print(f"{'PASS' if passed else 'FAIL'} {label} | {archive} | {status} | {count} | {row.get('summary', '')}", flush=True)
                failed |= not passed
    for catalog, position in [("2MASS PSC", ORION), ("AllWISE", (187.277915, 2.052388))]:
        coord = SkyCoord(*position, unit="deg", frame="icrs")
        row = query_irsa_catalog(coord, 30 * u.arcsec, catalog)
        passed = row["status"] == "OK" and row["count"] > 0
        print(f"{'PASS' if passed else 'FAIL'} IRSA | {catalog} | {row['status']} | {row['count']}", flush=True)
        failed |= not passed
    try:
        wavelength, flux, metadata = run_remote_query(fetch_sdss_spectrum, *SDSS_CONTROL, 5)
        passed = wavelength is not None and len(wavelength) > 0 and len(wavelength) == len(flux)
        print(f"{'PASS' if passed else 'FAIL'} SDSS tutorial target | spectrum download | {metadata}", flush=True)
    except Exception as exc:
        passed = False
        print(f"FAIL SDSS tutorial target | spectrum download | {type(exc).__name__}: {exc}", flush=True)
    return int(failed or not passed)


if __name__ == "__main__":
    raise SystemExit(main())
