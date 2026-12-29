# Local validation for v0.1.0

Executed with Python 3.12.16 on Linux, using temporary synthetic files.

- 15 unit tests passed (8 reused from the original starter).
- End-to-end demo passed: 4 incoming files; 2 matching duplicate occurrences; 1 match in the existing backup; 3 missing occurrences; 3 unique contents.
- Verified recovery audit: 3/3 destinations passed.
- Verified deduplicated-copy audit: 3/3 destinations passed.
- Verified chronological-copy audit: 4/4 destinations passed.
- Included tests exercise changed-source rejection, path traversal/unsafe names, existing destination protection, altered-copy audit failure, links, chronology and overlapping-root rejection.
- Windows/Linux CI is configured but has not yet been executed on GitHub. The optional Android GUI was reused from the earlier project; no real phone was connected in this validation.

The test inputs are entirely synthetic. The original personal media archive was not accessed or changed.
