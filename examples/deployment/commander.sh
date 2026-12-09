#!/bin/bash
# Run softioc_toolkit's commander.sh for this deployment.
cd "$(dirname "${BASH_SOURCE[0]}")" && exec bash core/commander.sh "$@"
