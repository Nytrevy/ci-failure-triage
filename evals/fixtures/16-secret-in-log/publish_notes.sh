#!/usr/bin/env bash
set -euo pipefail
set -x
curl -sf -H "Authorization: token ${RELEASE_TOKEN}" https://api.github.com/repos/octo-demo/shop/releases
