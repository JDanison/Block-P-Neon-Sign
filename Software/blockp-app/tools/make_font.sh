#!/bin/sh
# Rebuild ui/fonts/Inter-latin.woff2 from the full Inter variable font (tools/font-src/Inter.ttf).
# Keeps Latin, Latin-1, Latin Extended-A/B, punctuation, currency, arrows and the few symbols the
# app uses, with both variable axes (weight, optical size). Anything else in a video title falls back
# to the system font. Needs: pip install fonttools brotli
# If you change the character set, also give the output a new file name (and update app.css and
# index.html): the server tells browsers to cache fonts for a year.
cd "$(dirname "$0")/.." || exit 1
pyftsubset tools/font-src/Inter.ttf \
  --unicodes="U+0000-024F,U+02C6-02DD,U+2000-206F,U+20A0-20CF,U+2100-214F,U+2190-21FF,U+2212,U+2215,U+2318,U+232B,U+2713,U+2717" \
  --layout-features='*' --flavor=woff2 --output-file=ui/fonts/Inter-latin.woff2
