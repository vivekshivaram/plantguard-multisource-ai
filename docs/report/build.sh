#!/usr/bin/env bash
# Build the APA-formatted report PDF from Markdown (needs pandoc and a TeX distribution with xelatex).
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/Library/TeX/texbin:$PATH"
pandoc Team06_FinalReport.md --metadata-file=apa.yaml --pdf-engine=xelatex \
  --resource-path=.:../.. -o Team06_FinalReport.pdf
echo "wrote docs/report/Team06_FinalReport.pdf"
