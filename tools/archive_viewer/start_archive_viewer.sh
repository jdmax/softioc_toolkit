#!/bin/bash
# Start the EPICS Archive Viewer web application for the deployment in the current
# folder. Reads the archiver's CSV files from archive/data by default.
# Needs streamlit, pandas and plotly, which are not in requirements.txt.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f venv/bin/activate ]; then source venv/bin/activate; fi

echo "Starting EPICS Archive Viewer..."
echo "The viewer will be available at http://localhost:8501"
echo "Press Ctrl+C to stop"

streamlit run "$HERE/archive_viewer.py" \
    --server.port 8501 \
    --server.address localhost \
    --server.headless true \
    --browser.gatherUsageStats false \
    --theme.primaryColor "#1f77b4" \
    --theme.backgroundColor "#ffffff" \
    --theme.secondaryBackgroundColor "#f0f2f6" \
    --theme.textColor "#262730"
