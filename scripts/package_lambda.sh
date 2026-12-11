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
rm -f "$DIST_DIR/thumbnailer_lambda.zip"

STAGE="$BUILD_ROOT/thumbnailer"
mkdir -p "$STAGE/app"

if [[ "$SKIP_DEPS" == "false" ]]; then
  python3 -m pip install \
    --quiet \
    --no-cache-dir \
    --platform manylinux2014_x86_64 \
    --implementation cp \
    --python-version 3.12 \
    --only-binary=:all: \
    --target "$STAGE" \
    -r "$BACKEND_DIR/requirements-lambda.txt"
fi

cp -R "$BACKEND_DIR/processor" "$STAGE/processor"
cp "$BACKEND_DIR/app/__init__.py" "$STAGE/app/__init__.py"
cp "$BACKEND_DIR/app/imaging.py" "$STAGE/app/imaging.py"
find "$STAGE" -name "__pycache__" -type d -exec rm -rf {} +

(
  cd "$STAGE"
  python3 -m zipfile -c "$DIST_DIR/thumbnailer_lambda.zip" .
)

echo "Built AWS Lambda thumbnailer package:"
ls -lh "$DIST_DIR/thumbnailer_lambda.zip"
