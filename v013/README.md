# FORGE v0.13 native workbench (private pilot)

Plain browser UI and FastAPI reuse the standalone transit engine without Streamlit.
This is an ephemeris-guided analysis for calibrated, unsaturated, single-HDU
ground-based CCD image sequences; not a general FITS viewer, pipeline for all
astronomy, blind detector, or implementation of the XO-2b saturated-wing research.

## Run and test locally / FORNAX

From the repository root, use Python 3.12 and a dedicated virtual environment:
```sh
python3.12 -m venv .venv-v013
source .venv-v013/bin/activate
python -m pip install -r v013/requirements.txt httpx==0.28.1
python -m pip check
python -m unittest discover -s v013 -p 'test_*.py' -v
python -m uvicorn v013.app:app --host 127.0.0.1 --port 8080 --workers 1
```
Open http://127.0.0.1:8080 locally, or use an authenticated notebook/SSH
port-forward on FORNAX rather than exposing the port. Relative links support
a trailing-slash proxy prefix (not yet verified on FORNAX).

## Private Cloud Run deployment

Prepare a separate Cloud project, link billing, and create a project-scoped
$25/month budget alert with thresholds at 50%, 90%, and 100%. Budget alerts are
not spending caps. Check identity and billing in Cloud Console. From the root
of this branch in Cloud Shell:
```sh
export FORGE_PROJECT_ID='your-dedicated-project-id'
export FORGE_PROJECT_NUMBER='your-project-number'
bash v013/deploy-private.sh
```
The script verifies project number, rejects the existing Mission Control project,
requires explicit confirmation, enables three APIs, and deploys a private service
in us-west1 with one instance, 1 CPU, 2 GiB memory and zero minimum instances.
Build, storage and requests may incur charges. The Cloud Shell account needs
deployment/build permissions; do not grant broad roles or publish credentials.
If an IAM or build error occurs, preserve the exact message and resolve the
specific permission before retrying.

Test with an authenticated local proxy:
```sh
gcloud run services proxy forge-v013-pilot --project "$FORGE_PROJECT_ID" --region us-west1 --port 8080
```
In Cloud Shell use Web Preview on port 8080. The proxy must be authenticated
with a principal granted Cloud Run Invoker. Do not enable unauthenticated access.

## Acceptance gate

Local tests cover the original engine and the native upload/preview/analysis/ZIP
API, including synthetic 1% area-ratio recovery, 100 block bootstraps and output
hash checks; access and bad-input rejection are tested. Cloud build, actual
browser clicking, Cloud Shell proxy, FORNAX, real HAT-P-32b files and independent
external users still require verification. Reconcile differences against the
original benchmark before citing numerical parity. This pilot has one ephemeral
session, expires after one hour of inactivity, requires one process and may lose
data when restarted or scaled down. It is not production-ready. No persistence,
durable job scheduling, independent account authentication, abuse/rate limiting,
cross-instance sessions or browser recovery after reload. Cloud Run IAM is the
outer security boundary. Keep private until persistent storage, quotas, cleanup,
privacy and abuse protections, and load testing are implemented and reviewed.
Protect the live site and existing Streamlit workflow until cutover.
