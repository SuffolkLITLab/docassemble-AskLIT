# Estate planning questionnaire benchmark

We used the installed TrustAndEstatesDemo
client questionnaire on local Docassemble 1.10.15. The package has 6,017 lines
of interview YAML across 12 files. The test exercises the opening personal
information screen and marital status screen, not every branch or a fully
populated estate plan.

In each fresh Chromium session, we entered a fictional name, continued, went
back, corrected Jim to Pat and continued again. The open chat runs verified
the updated name in the context preview. There were six measured sessions
per mode after one warm-up per mode. Baseline and open order alternated.
The table reports medians across 18 AJAX transitions per mode.

| Mode | Submit to daPageLoad | Additional Docassemble actions per transition | Time from daPageLoad to refreshed context |
| --- | ---: | ---: | ---: |
| Original questionnaire | 236 ms | 0 | — |
| Widget never opened | 252 ms | 0 | — |
| Chat open | 263 ms | 1 | 55 ms |

The first open took a median 73 ms after clicking the launcher. Context
refresh is asynchronous. The user can work on the new question during the
refresh, but sending is paused to avoid using the previous screen.

Enabling structured question data increased the decoded Next response from
48,116 to 100,600 bytes and Back from 173,137 to 224,441 bytes, even before
opening chat. The separate read-only action returned 329–356 bytes. Actual
transfer sizes depend on compression. The additional round trip can cost
more on a remote server. These are local, single-user measurements with
overlapping timing ranges. They do not measure model latency, concurrent
load, slow networks or late-interview session size.

## Reproduce

This test requires separate access to the private TrustAndEstatesDemo package.
Install it and docassemble.AskLIT on a local Docassemble test instance at
`http://localhost`. In a disposable test installation, copy `base.yml` and
`bench.yml` from this directory into the installed AskLIT package’s
`data/questions/`. Install Playwright and Chromium as in the main README.
Set `PHONE_JS` to a local copy of the phone-input dependency used by your
Assembly Line installation. The test blocks external requests, uses no
AskLIT provider and expects that dependency to initialize phone fields.

```sh
curl -fsSL https://cdn.jsdelivr.net/npm/intl-tel-input@25.12.5/build/js/intlTelInput.min.js -o /tmp/intl.js
PHONE_JS=/tmp/intl.js python benchmarks/estate.py 6
```

The output includes median DOMContentLoaded times for fresh browser contexts,
navigation times, decoded response bytes and context refresh times. The
adapter waits for the first click before loading settings, prior answers
or saved chat credentials. Once activated it keeps refreshing even when
minimized, until the page is fully reloaded.

### Stress test with unrelated answers

To simulate a larger saved session, prepend `synthetic.yml` to each wrapper.
This adds 2,000 strings in a dictionary that the adapter has no permission
to share. Copy the two generated files to the same test package directory
before running the last command.

```sh
for name in base bench; do
  { cat benchmarks/synthetic.yml; echo '---'; cat "benchmarks/$name.yml"; } > "/tmp/large-$name.yml"
done
# Install /tmp/large-base.yml and /tmp/large-bench.yml on the test server.
PHONE_JS=/tmp/intl.js LARGE_SESSION=1 python benchmarks/estate.py 6
```

In the local stress test the synthetic dictionary serialized to 549,781
bytes. We measured another 18 transitions per mode. Median navigation was
249 ms without the package, 251 ms with chat unopened and 262 ms with chat
open. Refreshing context took a median 57 ms after navigation. The median
action response stayed at 356 bytes, and the preview contained the edited
name and no synthetic entries. This checks the size of the returned data.
It does not establish a bound on server work for complex Docassemble objects.
