# Independent Kepler archival period recovery — 2026-11-27

Status: first-pass signal recovery, not planetary validation. Results transcribed from investigator-supplied TrevinoCFD console output; underlying JSON, plots, code and download checksums remain to be archived and audited.

## Data and methods
Kepler Bonus Background Light Curves v1.0, obtained from the Mikulski Archive for Space Telescopes by coordinate query and exact Kepler Input Catalog identifier. All three files reportedly verified locally; original archive photometry, not independent pixel-level extraction. The stitched LIGHTCURVE_STITCHED extension supplies TIME, QUARTER, PSF_FLAT_FLUX, PSF_FLAT_FLUX_ERR and SAP_QUALITY. Select finite times, fluxes and positive finite uncertainties, with SAP_QUALITY == 0; normalize flux and uncertainty by each quarter's positive median, sort by time. No reference periods supplied to search; target identities and expected periods known to investigators (not blind). Astropy Box Least Squares autopower, likelihood objective, 0.5–50 days, frequency_factor=3.0, trial durations 0.04, 0.06, 0.08, 0.12, 0.18, 0.24 days. Exact executed source and environment pending retrieval.

## Results
| Kepler Input Catalog identifier | Valid points | Quarters | Span (days) | Best period (days) | Depth (%) | Duration (hours) | Formal depth signal-to-noise | Epoch (BJD minus 2454833) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 10619192 (Kepler-17) | 44122 | 14 | 1459.49 | 1.485707 | 1.72597 | 1.920 | 3973.57 | 132.795728 |
| 5689121 | 46523 | 13 | 1426.45 | 13.769522 | 0.20128 | 1.920 | 38.94 | 136.312830 |
| 6691030 | 57940 | 18 | 1470.46 | 4.771956 | 0.33916 | 1.440 | 31.08 | 120.617071 |

Total valid points: 148585. Positive control reference period 1.4857108 days (Désert et al. 2011, NASA Exoplanet Archive); candidate reference periods 13.77 and approximately 4.8 days (OpenAI, 2026-11-24). All three global maxima match reported periods to the reported precision for candidates; positive control difference approximately 0.33 seconds. No period uncertainties measured; precision of printed digits is not measurement accuracy. Formal depth signal-to-noise assumes supplied uncertainties and is not a calibrated false-alarm probability. Matching period alone does not establish matching transit epoch or astrophysical origin.

## Provenance
Archive identifiers: hlsp_kbonus-bkg_kepler_kepler_kic-010619192_kepler_v1.0; hlsp_kbonus-bkg_kepler_kepler_kic-005689121_kepler_v1.0; hlsp_kbonus-bkg_kepler_kepler_kic-006691030_kepler_v1.0.
Local artifacts to collect: download_manifest.json, run_period_search.py, results/search_summary.json, three periodograms and three folded-transit images, periodogram CSVs, package versions and runtime if available.

## Next tests
Inspect folded curves and periodogram aliases; compare epochs to original investigators if available; independent detrending of unflattened point spread function and aperture series; quarter and season consistency; odd/even and secondary eclipses; neighboring-source and centroid contamination; correlated noise and injection/recovery; independent Transit Least Squares search; catalog disposition checks; reproduce in NASA FORNAX. No planet confirmation or new discovery claim. Keep benchmark manuscript independent of uncompleted vetting; consider scope change after robustness tests.

## References
- https://openai.com/index/searching-for-distant-planets-with-astra/
- https://exoplanetarchive.ipac.caltech.edu/overview/Kepler-17%20b
- https://archive.stsci.edu/hlsp/kbonus-bkg
