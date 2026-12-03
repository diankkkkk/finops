#!/usr/bin/env bash
# Moved: the install is now scripts/setup.sh (config-driven via helix.config.env, idempotent,
# records Genie/dashboard IDs itself). Kept so old links and muscle memory still work.
exec "$(dirname "$0")/../../scripts/setup.sh" "$@"
