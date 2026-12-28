#!/usr/bin/env bash
# Puts the Lambda code, its packages and the articles in infra/backend.zip.
set -euo pipefail
content_dir=$(realpath "${1:?Usage: infra/build.sh <path to content/post in a learnitmyway checkout>}")
cd "$(dirname "$0")/.."
rm -rf infra/build infra/backend.zip
# The pruned packages are only for the command-line tools. Without them, the zip file is under Lambda's 50 MB limit.
uv export --quiet --frozen --no-dev --no-emit-project \
  --prune awscrt --prune fastembed --prune numpy --prune openai |
  uv pip install --quiet --target infra/build --python-version 3.13 \
    --python-platform x86_64-manylinux_2_28 --only-binary :all: -r -
cp -r src/ask_my_blog infra/build/
uv run load-articles "$content_dir" --out infra/build/articles.json
cp infra/run.sh infra/build/
# Pulumi can make the zip file from the folder, but then run.sh is not executable.
(cd infra/build && zip -qr ../backend.zip .)
