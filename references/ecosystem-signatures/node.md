# Node: jest, vitest, eslint, tsc, npm / pnpm / yarn

## jest / vitest

| Log text | Meaning | Category |
|---|---|---|
| `FAIL src/__tests__/price.test.ts` | first failing test file | 1 |
| `● price › applies coupon` then `Expected: 90` / `Received: 100` | assertion detail | 1 |
| `Tests: 1 failed, 24 passed` | summary | 15 |
| `× applies coupon` (vitest) / `FAIL  src/x.test.ts > suite > case` | vitest failure | 1 |
| `Exceeded timeout of 5000 ms for a test` | slow or hanging async code; flaky candidate | 2 |
| `A worker process has failed to exit gracefully` | open handles; usually noise | — |
| `Cannot find module '…' from 'src/x.ts'` | missing file/dep or path case mismatch (Linux is case-sensitive) | 5 / 12 |
| `SyntaxError: Cannot use import statement outside a module` | ESM/CJS config, often after a dep went ESM-only | 6 |
| `FATAL ERROR: … JavaScript heap out of memory` | OOM | 8 (or a leak) |

Snapshot failures (`› 1 snapshot failed`): real change in output. Do not suggest
`-u` (update snapshots) unless the user confirms the new output is intended.

## eslint / prettier

| Log text | Category |
|---|---|
| `  12:5  error  'x' is assigned a value but never used  no-unused-vars` | 3 |
| `✖ 3 problems (3 errors, 0 warnings)` | 3 (summary) |
| `[warn] src/a.ts` + `Code style issues found in 2 files. Run Prettier with --write` | 3 |
| `ESLint couldn't find the config` / `Failed to load plugin` | 6 / 7 |

## tsc

| Log text | Category |
|---|---|
| `src/a.ts(42,7): error TS2322: Type 'string \| undefined' is not assignable to type 'string'.` | 4 |
| `error TS2307: Cannot find module 'x' or its corresponding type declarations.` | 5 / 6 |
| `Found 2 errors in the same file, starting at: src/a.ts:42` | 4 (summary) |

New `@types/*` or `typescript` minor versions often add errors on unchanged code: compare
lockfile or installed versions.

## npm / pnpm / yarn

| Log text | Category |
|---|---|
| `npm ERR! code ERESOLVE` / `could not resolve dependency … peer` | 6 |
| `npm ci can only install packages when your package.json and package-lock.json … are in sync` | 7 |
| `ERR_PNPM_OUTDATED_LOCKFILE … frozen-lockfile` | 7 |
| `YN0028: The lockfile would have been modified by this install, which is explicitly forbidden.` (yarn berry) | 7 |
| `npm ERR! code EINTEGRITY` / `sha512-… integrity checksum failed` | 7 (or 8 if registry is degraded) |
| `npm ERR! code E503` / `ETIMEDOUT` / `ECONNRESET` against registry.npmjs.org | 8 |
| `npm ERR! code ELIFECYCLE` / `Command failed with exit code 1` | 15 (look above it) |
| `npm ERR! 404 Not Found - GET https://registry.npmjs.org/@scope%2fpkg` | 9 (private scope, missing NPM_TOKEN) or typo |
| `Unsupported engine` / `The engine "node" is incompatible` | 12 / 6 |

Fixes: regenerate the lockfile with the same package-manager version the workflow uses
(check `packageManager` in package.json, `corepack`), then commit it.
