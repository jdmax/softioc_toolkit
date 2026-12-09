#!/bin/bash
# Run the Commander TUI (tools/ioc_cli.py) for the deployment in the current folder.
# Uses venv/ in the current folder if there is one.
CORE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f venv/bin/activate ]; then source venv/bin/activate; fi
exec python "$CORE/tools/ioc_cli.py" "$@"
