#!/bin/bash
# Start the runner in this terminal (Linux, or for debugging). Normally it runs as a background service.
exec bash "$(dirname "$0")/run.sh"
