# Allure Results Source on S3

## Status

Accepted

### Date

2026-12-17

### Owner

kagw95

### Participants and approvers

kagw95, with the agent that maintains the package (discussion record in the session of 2026-12-17)

### Related ADRs

None. This is the first ADR of the package.

## Context

The package compares two runs of Allure results. So far it reads the results tree from a local
folder (`RESULTS_DIR`), but the real results live on a server: the runners of the testing platform
generate Allure results and publish them to S3. The user copies runs to a local machine by hand to
work around this, and the package must read the runs straight from S3.

Forces at play:

- The rule of the repository limits package scripts to the standard library of Python 3.9. The
  packages must install without pip dependencies.
- A results tree on S3 holds many runs, and each run holds many `*-result.json` files. Downloading
  a whole tree, or even the whole tree of one run without need, is slow and expensive.
- The comparison pipeline already splits into two stages: a snapshot file describes a run
  (`run-snapshot/v1`, keyed by `fullName`, with statuses, normalized steps, and aggregate counts),
  and the comparison logic works on two snapshots only. The raw result files are read once, to
  build a snapshot.
- The platform runners can, in the future, generate the snapshot at test time and publish it next
  to the results. The runners cannot call the scripts of this package, and the package cannot call
  the runners, so the snapshot generation will exist as two implementations.
- The comparison output must stay local: a results source on a remote service and the output
  folder of a comparison travel with neither.

## Decision

We will read the results of a run from S3 through a local cache, and we will treat the snapshot
file as the primary form of a run on S3.

1. **Source abstraction.** A results source is either a local tree (as today) or a prefix on S3.
   The S3 source lists the runs (cheap, metadata only) and materializes a run into a local cache
   that mirrors the tree layout `YYYY-MM-DD/HH-MM-SS/allure-results/`. All existing code above the
   source (run discovery, resolution, snapshot building, comparison) works on the cache and stays
   unchanged. The output of a comparison goes to the local `OUTPUT_DIR` either way.
2. **S3 access through the standard library.** The package speaks S3 with `urllib.request` and
   signs requests with AWS Signature V4 implemented inside the package (`hmac` and `hashlib`). We
   will not add boto3 or any other dependency. This covers AWS S3 and S3-compatible stores
   (custom endpoint).
3. **Credentials.** The scripts take credentials from the environment
   (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`), with a fallback file
   `.allure-results-compare/s3-credentials.json`. Without credentials the scripts try anonymous
   access, so a public bucket works. The scripts never print credentials.
4. **Source specification.** The user names the source either as a URL
   (`s3://bucket/prefix/` or `https://host/bucket/prefix/`) or as parts (`bucket`, `prefix`,
   `endpoint`, `region`). The config holds defaults (`S3_URL`, `S3_ENDPOINT`, `S3_REGION`), the
   command arguments override them; arguments win over config, config wins over built-in defaults.
5. **The list command downloads no raw result files.** `list` reads only the run listing plus one
   small file per run: the published snapshot, or `email-notification-results-generated.json`.
   Where neither exists, the counts columns hold `-`. This rule holds no matter how many runs the
   tree has.
6. **The compare command is the only bulk reader.** `compare` downloads the raw result files of
   exactly the two runs it compares, materializes them into the cache, and builds the snapshots.
7. **The published snapshot wins.** A run on S3 may hold `snapshot.json` inside its
   `allure-results/` folder, published by the runners. The package prefers it over the raw files
   after validating it (schema version, `run_id` against the run folder, aggregate consistent with
   the testcase set). A run without a published snapshot falls back to the raw files. This keeps
   the historical runs, published before the runners gain snapshot generation, comparable.
8. **Cache hygiene.** The cache lives under the system temporary directory, one subfolder per
   source, with a `source.txt` that records the source URL. The raw files of a run are deleted in
   the same script run that built the snapshot, so they live seconds. Snapshots and email files
   stay without a TTL; the user clears the cache on request, and the agent deletes the cache
   folder with its file tools. No TTL, no extra config key, no extra command.
9. **Snapshot format contract.** The snapshot schema becomes a published contract, documented
   with golden vectors, so the runner implementations and this package agree without calling each
   other.

### Justification

- boto3 was rejected: it is a third-party dependency, and the repository rule limits the scripts
  to the standard library. A presigned-URL approach was rejected too: it moves the signing burden
  to the user and cannot list a prefix conveniently.
- Downloading every run for `list` was rejected: the trees hold many files per run, `list` is a
  helper, and `compare` is the main function. The counts come from the snapshot or the email file,
  which the runners publish with every run anyway.
- Caching raw files instead of snapshots was rejected: the snapshot is the only form the
  comparison reads, so raw files are waste after the snapshot exists.
- TTL-based cache cleanup was rejected: the cache holds only small snapshot files, and a TTL adds
  a config key and machinery for no real volume. Explicit cleanup on request is enough.
- Having the runners call `run_snapshot.py` of this package was rejected as technically
  impossible in both directions. The risk of two diverging snapshot implementations is handled by
  the format contract and the golden vectors, not by code sharing.
- A snapshot-only mode (no raw-file fallback) was rejected for now: the runners do not publish
  snapshots yet, and the historical runs hold only raw files.

## Consequences

- The snapshot schema `run-snapshot/v1` is now a stable contract. A change to the normalization
  rules or the schema needs a version bump and a migration thought, because published snapshots
  live on S3 independent of the package releases.
- The package needs a specification page for the snapshot format and golden vectors in its test
  data, so a runner implementation can be checked against the package without integration.
- New error cases enter the user guide: a bad source URL, an unreachable endpoint, denied access,
  a missing bucket or prefix, and a listing that exceeds the page guard.
- A run that has neither a snapshot, nor an email file, nor readable results shows dashes in
  `list`, and `compare` falls back to the raw files; no path silently downloads a whole tree.
- The cache grows without bound until the user clears it, but only with snapshot-sized files.
- The decision to prefer a published snapshot is scheduled for review when the runners gain
  snapshot generation; the raw-file fallback then becomes a compatibility path for old runs.
