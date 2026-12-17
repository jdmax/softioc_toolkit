#!/bin/bash
# Run softioc_toolkit's start_ioc_manager.sh for this deployment.
cd "$(dirname "${BASH_SOURCE[0]}")" && exec bash core/start_ioc_manager.sh "$@"
