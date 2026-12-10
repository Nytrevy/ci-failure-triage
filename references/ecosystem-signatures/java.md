# Java: Maven, Gradle

## Maven

| Log text | Meaning | Category |
|---|---|---|
| `[ERROR] COMPILATION ERROR :` then `[ERROR] /…/Cart.java:[27,16] cannot find symbol` | compile error; `[line,col]` | 5 |
| `[ERROR] Tests run: 12, Failures: 1, Errors: 0` + `[ERROR] CartTest.discount:41 expected:<18.0> but was:<22.0>` | test failure | 1 |
| `[INFO] BUILD FAILURE` / `[ERROR] Failed to execute goal …` | summary | 15 |
| `Could not resolve dependencies for project` / `Could not find artifact` | 6, or 9 for private repos (missing credentials in settings.xml) | 6 / 9 |
| `Non-resolvable parent POM` | parent POM not fetched: version drift (6) or repo outage (8) | 6 / 8 |
| `Transfer failed for https://repo.maven.apache.org … 503` | registry outage | 8 |
| `Checkstyle violations` / `spotless:check … violations` | style/format gate | 3 |
| `java.lang.OutOfMemoryError: Java heap space` | 8, or a leak | 8 |
| `The forked VM terminated without properly saying goodbye` | surefire fork crash, usually OOM | 8 |

## Gradle

| Log text | Meaning | Category |
|---|---|---|
| `* What went wrong:` + `Execution failed for task ':app:compileJava'.` | the failing task; read the lines just above for the error | 5 |
| `CartTest > discount() FAILED` + `org.opentest4j.AssertionFailedError: expected: <18.0> but was: <22.0>` | test failure | 1 |
| `FAILURE: Build failed with an exception.` / `BUILD FAILED in 1m 3s` | summary | 15 |
| `Could not resolve all files for configuration` | 6 / 8 / 9 |
| `Unsupported class file major version 65` | JDK version mismatch (setup-java) | 12 / 6 |
| `Gradle Wrapper validation failed` / checksum | 7 (or a tampered wrapper: flag to the user) |
| `Daemon … disappeared unexpectedly` / `Gradle build daemon has been stopped: JVM GC thrashing` | 8 |

Notes:
- Test reports are in `build/reports/tests` / `target/surefire-reports`; the log often only
  has the summary. If the workflow uploads them as artifacts: `gh run download RUN_ID -n <name>`.
- Interleaved parallel test output: search for the first `FAILED` / `<<< FAILURE!`.
