# FORGE Web App v0.1

A lightweight Streamlit front end for the existing FORGE Orion workflow.

## Features

- Enter RA/Dec
- Choose Point source or Morphology region
- Acquire SDSS optical imagery
- Acquire 2MASS J/H/K imagery
- Display all four bands together
- Upload `wcs_candidates.csv`
- Run a simple local-background sector asymmetry test

## Run locally

```bash
pip install -r webapp/requirements.txt
streamlit run webapp/app.py
```

## Deploy on Streamlit Community Cloud

Use:
- Repository: `terrytrevino/FORGE-astronomy`
- Branch: `main`
- Main file path: `webapp/app.py`

## Next version

v0.2 can wire in:
- 2MASS catalog colors
- aperture photometry
- radial/azimuthal morphology
- point-source candidate ranking
- persistent target library
- downloadable analysis reports

## Standalone archive explorer

From the repository root, install the standalone dependencies and start the server:

```sh
python -m pip install -r webapp/requirements-native.txt
gunicorn --chdir webapp --bind 127.0.0.1:8000 --timeout 120 native_console:app
```

Open http://127.0.0.1:8000. The explorer supports object-name resolution,
coordinate searches against MAST, SDSS spectroscopy, IRSA and ALMA, and
shareable Field Briefs. Existing v0.12 brief tokens can be opened by carrying
the `?brief=...` query string to the new console. It links to the public
Streamlit console for workflows still being migrated.
