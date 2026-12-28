#!/usr/bin/env bash
# Run in Google Cloud Shell from the root of the checked-out FORGE repository.
set -euo pipefail
PROJECT="${FORGE_PROJECT_ID:?Export the dedicated FORGE project ID first}"
NUMBER="${FORGE_PROJECT_NUMBER:?Export the dedicated FORGE project number first}"
REGION="${FORGE_REGION:-us-west1}"
test "$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')" = "$NUMBER"
test "$PROJECT" != s4a-mission-control
echo "Deploying private pilot to $PROJECT ($NUMBER), $REGION"
echo "Confirm billing and the project-only budget alert are already configured."
read -r -p "Type DEPLOY to enable APIs and deploy (billable): " answer
test "$answer" = DEPLOY
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --project "$PROJECT"
STAGING="$(mktemp -d)"
trap 'rm -rf "$STAGING"' EXIT
mkdir -p "$STAGING/v013" "$STAGING/webapp"
cp v013/{app.py,requirements.txt} "$STAGING/v013/"
cp -R v013/static "$STAGING/v013/"
cp v013/Dockerfile "$STAGING/Dockerfile"
cp webapp/transit_engine.py "$STAGING/webapp/"
gcloud run deploy forge-v013-pilot --source "$STAGING" --project "$PROJECT" --region "$REGION" \
 --no-allow-unauthenticated --min-instances=0 --max-instances=1 --concurrency=4 --cpu=1 --memory=2Gi --timeout=900
gcloud run services describe forge-v013-pilot --project "$PROJECT" --region "$REGION" --format='value(status.url)'
