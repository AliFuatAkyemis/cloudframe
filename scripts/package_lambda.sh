#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
DIST_DIR="$ROOT_DIR/dist/lambdas"
BUILD_ROOT="$(mktemp -d)"

cleanup() {
  rm -rf "$BUILD_ROOT"
}
trap cleanup EXIT

SKIP_DEPS="false"
if [[ "${1:-}" == "--skip-deps" ]]; then
  SKIP_DEPS="true"
fi

mkdir -p "$DIST_DIR"
rm -f "$DIST_DIR/api_lambda.zip" "$DIST_DIR/thumbnailer_lambda.zip"

# 1. Package API Lambda (FastAPI + Mangum + PyJWT + backend/app)
API_STAGE="$BUILD_ROOT/api"
mkdir -p "$API_STAGE"

if [[ "$SKIP_DEPS" == "false" ]]; then
  python3 -m pip install \
    --quiet \
    --no-cache-dir \
    --platform manylinux2014_x86_64 \
    --implementation cp \
    --python-version 3.12 \
    --only-binary=:all: \
    --target "$API_STAGE" \
    -r "$BACKEND_DIR/requirements-api-lambda.txt"
fi

cp -R "$BACKEND_DIR/app" "$API_STAGE/app"
find "$API_STAGE" -name "__pycache__" -type d -exec rm -rf {} +

(
  cd "$API_STAGE"
  python3 -m zipfile -c "$DIST_DIR/api_lambda.zip" .
)

# 2. Package S3-Triggered Thumbnailer Lambda (Pillow + PyJWT + processor + shared modules)
THUMB_STAGE="$BUILD_ROOT/thumbnailer"
mkdir -p "$THUMB_STAGE/app"

if [[ "$SKIP_DEPS" == "false" ]]; then
  python3 -m pip install \
    --quiet \
    --no-cache-dir \
    --platform manylinux2014_x86_64 \
    --implementation cp \
    --python-version 3.12 \
    --only-binary=:all: \
    --target "$THUMB_STAGE" \
    -r "$BACKEND_DIR/requirements-lambda.txt"
fi

cp -R "$BACKEND_DIR/processor" "$THUMB_STAGE/processor"
cp "$BACKEND_DIR/app/__init__.py" "$THUMB_STAGE/app/__init__.py"
cp "$BACKEND_DIR/app/imaging.py" "$THUMB_STAGE/app/imaging.py"
cp "$BACKEND_DIR/app/firestore_rest.py" "$THUMB_STAGE/app/firestore_rest.py"
cp "$BACKEND_DIR/app/secrets.py" "$THUMB_STAGE/app/secrets.py"
find "$THUMB_STAGE" -name "__pycache__" -type d -exec rm -rf {} +

(
  cd "$THUMB_STAGE"
  python3 -m zipfile -c "$DIST_DIR/thumbnailer_lambda.zip" .
)

echo "Built AWS Lambda deployment packages:"
ls -lh "$DIST_DIR/api_lambda.zip" "$DIST_DIR/thumbnailer_lambda.zip"
