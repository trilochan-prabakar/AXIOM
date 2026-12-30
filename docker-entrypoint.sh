#!/bin/sh
set -eu
uvicorn answerpatch.api:app --host 0.0.0.0 --port 8000 &
exec streamlit run src/answerpatch/ui.py --server.address=0.0.0.0 --server.port=8501
