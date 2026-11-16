#!/usr/bin/env bash
# Start the tracker: ./run.sh   (then open http://127.0.0.1:5000)
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
python app.py
