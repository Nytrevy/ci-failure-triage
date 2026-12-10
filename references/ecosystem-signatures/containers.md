# Containers: docker build, buildx, registry auth

## Build

| Log text | Meaning | Category |
|---|---|---|
| `#12 [build 4/7] RUN npm ci` + `#12 ERROR: process "/bin/sh -c npm ci" did not complete successfully: exit code: 1` | a Dockerfile step failed; read the lines of that `#12` step above the ERROR | depends on the step's output |
| `ERROR: failed to solve: process "…" did not complete successfully` | summary of the step above | 15 |
| `failed to compute cache key: "/app/dist" not found` | file not in the build context (`.dockerignore`, wrong context path, artifact not built) | 5 |
| `failed to solve: <image>: not found` / `manifest unknown` | base image tag removed or typo | 6 / 13 |
| `no match for platform in manifest` | arch mismatch (arm64 vs amd64) | 12 |
| `exec /usr/bin/sh: exec format error` | running an image built for another arch | 12 |
| `no space left on device` during build | 8 (prune, smaller layers, or bigger runner) |
| `toomanyrequests: You have reached your pull rate limit` | Docker Hub anonymous limit | 8 (log in to Docker Hub or mirror the base image) |

## Registry auth

| Log text | Category |
|---|---|
| `denied: requested access to the resource is denied` | 13 |
| `unauthorized: authentication required` | 13 |
| `Error response from daemon: Get https://ghcr.io/v2/: denied` | 13 |
| `failed to fetch oauth token: unexpected status: 401 Unauthorized` | 13 |
| `Error: Cannot perform an interactive login from a non TTY device` (docker login without password) | 13 / 9 (secret empty) |
| ECR: `no basic auth credentials` / `The security token included in the request is expired` | 13 / 9 |

Checks:
- GHCR push needs `permissions: packages: write` and login with `${{ github.actor }}` /
  `${{ secrets.GITHUB_TOKEN }}`; the image name's owner must be lowercase.
- Fork PRs have no secrets and a read-only token: push steps must be skipped for forks
  (`if: github.event.pull_request.head.repo.full_name == github.repository`). Do not
  suggest `pull_request_target` to get secrets for fork code without a security warning.
- If the package exists but is owned by another repo, the workflow's repo needs access in
  the package settings (a maintainer must change this; ask, do not do it).
