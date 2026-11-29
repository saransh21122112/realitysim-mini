#!/bin/sh
# Fingerprint of everything that must NOT change when a new domain is added.
cd "$(dirname "$0")/.." && find simulation_engine backend frontend/src -type f \( -name '*.py' -o -name '*.js' -o -name '*.jsx' -o -name '*.css' -o -name '*.html' \) | sort | xargs shasum | shasum
