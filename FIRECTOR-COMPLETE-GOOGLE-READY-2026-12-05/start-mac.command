#!/bin/bash
set -e
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo 'Python 3 is required. Install Python first.'
  read -r -p 'Press Enter to close...' unused
  exit 1
fi
if [ ! -d .venv ]; then
  echo 'Creating Python virtual environment...'
  python3 -m venv .venv
fi
source .venv/bin/activate
python3 -m pip install -r requirements.txt
if [ ! -f .env ]; then
  echo ''
  echo 'NOTE: .env is missing. To display VIIRS/MODIS, copy .env.example to .env and insert your own NASA FIRMS key.'
  echo 'The site can still start without that key, but NASA feeds will be unavailable.'
fi
echo 'Opening FIRECTOR at http://127.0.0.1:9100/'
python3 -m uvicorn world_server:app --host 127.0.0.1 --port 9100
