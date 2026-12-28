# FORGE Transit Photometry | public alpha 0.1 (release candidate)

This independent module does not contain or require the private benchmark code or observations. It is a new self-service tool for a **single known transit in calibrated ground-based image sequences**. The main archive explorer and Field Brief remain unchanged. The existing HAT-P-32b, XO-2b and Kepler research benchmarks remain separate; historical benchmark evidence is not validation of this new engine.

## Run (local PC, Linux, or own authenticated Fornax JupyterLab)
Clone the public FORGE Astronomy repository at the reviewed release revision. In its root create a fresh environment:
```bash
python -m venv .venv-transit
.venv-transit/bin/python -m pip install -r webapp/transit_requirements.txt
.venv-transit/bin/python -m streamlit run webapp/pages/1_Transit_Photometry.py --server.address 127.0.0.1 --server.port 8501
```
On Windows use `.venv-transit\Scripts\python.exe`. Fornax users open their own authenticated JupyterLab proxy for port 8501, never another user's proxy URL. Local users open http://127.0.0.1:8501. The full archive explorer can also discover the new Streamlit page through its built-in page navigation once the branch is deployed.

## User inputs and procedure
- 20–300 calibrated bias/dark/flat-corrected, same-site, same-filter, same-field images; 16 MiB each, 256 MiB total. Single two-dimensional primary HDU only, noncompressed FITS/fit/fts. Do not upload images you do not have permission to process. No raw calibration, cubes or multi-HDU files.
- UTC ISO DATE-OBS must be **exposure-start** and EXPTIME seconds. Verify header semantics, clock synchronization, detector gain, read noise and linearity limit externally. A filename is not a timestamp.
- Select the target and at least two isolated comparison stars using zero-based x,y in the first chronological image. Supply target ICRS RA/Dec, observing-site geodetic coordinates, known period, expected BJD TDB transit midpoint, fixed a/R*, inclination, and appropriate quadratic limb darkening. The model assumes a circular orbit and computes exposure integration. Incorrect inputs can yield incorrect science.
- Run, inspect both baseline sides, light curve, residuals, comparison-star count columns, model comparison and uncertainty. Download ZIP; contains config, fit, photometry, block-resampling trials, image and manifest (hashes of every input and product).
- No network calls in engine; IERS data are installed with dependencies. Out-of-range timing errors stop rather than silently using degraded timing. Compare file hashes against your own archive.
- No automatic detector linearity, saturation recovery, arbitrary field identification, outlier masking, transit discovery, calibration, multi-transit or space-based analysis. Raw FITS are not written to disk or included in result archives. No login/account isolation guarantee for public hosting; use local/Fornax for private data. Public deployment requires resource limits, privacy policy, load tests and real-observation acceptance.

## Verification
```bash
python -m unittest discover -s tests -p 'test_transit_*.py' -v
```

Local Linux Python 3.12.16 with Astropy 7.2.4, batman 2.5.3, Streamlit 1.69.0: synthetic recovery and product checksum test; malformed, duplicate, path traversal, timing, saturation, invalid geometry, coverage and count rejection; Streamlit AppTest upload/form/analysis/download state and separate-session isolation, malformed upload rejection. 51 synthetic exposures: injected squared radius ratio 0.010000, fitted 0.010208, residual RMS 0.654 ppt. Simulation shares the transit model family and is not a real observational validation.

Before general production release: independent HAT-P-32b (actual observations, compare different estimator and fixed model without requiring equality), authorized separate real target, independently generated injections/nulls and systematic sensitivity, Windows/Fornax clean installs, hosted browser and proxy file-size tests, concurrent load/abuse limits and review. Never claim a planet detection from a single alpha fit or infer physical accuracy from same-input numerical agreement.
