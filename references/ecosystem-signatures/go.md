# Go

| Log text | Meaning | Category |
|---|---|---|
| `--- FAIL: TestInvoiceRounding (0.00s)` then `invoice_test.go:58: got 10.01, want 10.00` | test failure; the `_test.go:N` line is the assertion | 1 |
| `FAIL	github.com/o/r/billing	0.012s` | package summary | 15 |
| `panic: runtime error: index out of range [3] with length 3` + `goroutine N [running]:` | panic; the first frame in your module is the cause | 1 / 5 |
| `panic: test timed out after 10m0s` | hang or deadlock; check `goroutine` dump for blocked goroutines | 2 / 8 |
| `WARNING: DATA RACE` (`-race`) | real concurrency bug, even if it looks flaky | 1 |
| `./x.go:12:5: undefined: Foo` / `cannot use x (variable of type int) as string value` | compile error | 5 |
| `go: updates to go.mod needed; to update it: go mod tidy` | 7 |
| `missing go.sum entry for module providing package` | 7 |
| `verifying module: checksum mismatch` | 7 (or a re-tagged upstream version) |
| `go: module x requires go >= 1.23 (running go 1.22)` | 6 / 12 |
| `golangci-lint` output `x.go:3:2: … (errcheck)` | 3 |
| `gofmt -l` lists files / `File is not gofmt-ed` | 3 |

Notes:
- `go test ./...` runs packages in parallel; output is interleaved per package. Group by the
  `FAIL	<pkg>` lines, then read each package's first `--- FAIL`.
- `-count=1` disables the test cache. Results from cache (`(cached)`) mean the package
  did not rerun.
- A test that fails only with `-race` or only under `-p` parallelism is a real race, not flake.
- `setup-go` with `go-version-file: go.mod` vs a fixed version: mismatch explains
  "requires go >=" failures.
