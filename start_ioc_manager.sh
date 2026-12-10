#!/bin/bash
# Start the IOC manager for the deployment in the current folder, in a detached
# screen session named "ioc-manager". Uses venv/ in the current folder if there is one.
CORE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f venv/bin/activate ]; then source venv/bin/activate; fi
screen -dmS "ioc-manager" python "$CORE/ioc_manager.py"
