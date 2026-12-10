# Rust: cargo, clippy, rustfmt

| Log text | Meaning | Category |
|---|---|---|
| `error[E0425]: cannot find value 'x' in this scope` + `--> src/a.rs:27:18` | compile error; the `-->` line is the location | 5 |
| `error: could not compile 'crate' (lib) due to 2 previous errors` | summary | 15 |
| `error: aborting due to N previous errors` | summary | 15 |
| `thread 'tests::it_works' panicked at src/lib.rs:10:5:` + `assertion 'left == right' failed` | test failure | 1 |
| `test result: FAILED. 10 passed; 1 failed` | summary | 15 |
| `error: the lock file Cargo.lock needs to be updated but --locked was passed` | 7 |
| `error: failed to select a version for the requirement` | 6 |
| `package 'x v1.2.0' cannot be built because it requires rustc 1.80 or newer` | 6 (MSRV) / 12 |
| clippy `error: this expression creates a reference … ` + `= note: '-D clippy::needless-borrow' implied by '-D warnings'` | 3 |
| `Diff in /home/runner/work/r/r/src/a.rs at line 3:` (cargo fmt --check) | 3 |
| `error: linker 'cc' not found` / `could not find system library 'openssl'` | 12 (missing system package) |
| `SIGKILL` / `signal: 9` during compilation | 8 (OOM; reduce `-j` or use a bigger runner) |

Notes:
- `dtolnay/rust-toolchain@stable` moves with every Rust release. New clippy lints on
  unchanged code = category 6; pin the toolchain or fix the lints.
- The first `error[E…]` is the root; later errors in the same crate are often caused by it.
- Doctests fail as `---- src/lib.rs - foo (line 12) stdout ----`.
