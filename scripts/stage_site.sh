#!/usr/bin/env bash
# Stage only the files the public site needs into _site/ (or the dir given as $1).
# Used by .github/workflows/static.yml and for local previews:
#   bash scripts/stage_site.sh && python3 -m http.server -d _site 8000
# Anything not listed here (scripts, docs, cloudflare/, notebooks, the
# predictive-maintenance package) is NOT published.
set -euo pipefail
cd "$(dirname "$0")/.."
out="${1:-_site}"
rm -rf "$out"
mkdir -p "$out"
cp index.html 404.html CNAME robots.txt sitemap.xml "$out/"
cp -r assets charts demo "$out/"
mkdir -p "$out/projects"
cp -r projects/gmi-savings-tracker "$out/projects/"
# Archived write-ups linked from the "Coming soon" section (noindex pages).
for page in \
  projects/amazon-product-customer-intelligence/docs/01_exploratory_analysis.html \
  projects/google-search-trends-market-intelligence/docs/01_exploratory_analysis.html \
  projects/netflix-content-strategy-intelligence/docs/01_analysis.html; do
  mkdir -p "$out/$(dirname "$page")"
  cp "$page" "$out/$page"
done
echo "staged $(find "$out" -type f | wc -l) files into $out"
