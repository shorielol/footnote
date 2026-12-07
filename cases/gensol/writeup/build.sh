#!/bin/sh
# Rebuilds case-study.pdf from case-study.md. Needs pandoc and Google Chrome.
set -eu
cd "$(dirname "$0")"
pandoc case-study.md --standalone --embed-resources --css style.css -o case-study.html
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --disable-gpu \
  --no-pdf-header-footer --print-to-pdf=case-study.pdf "file://$(pwd | sed 's/ /%20/g')/case-study.html"
rm case-study.html
