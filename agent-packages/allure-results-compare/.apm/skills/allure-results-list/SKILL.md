---
name: allure-results-list
description: Use when the user asks which runs the results tree holds, or to list the runs of Allure tests, for example "list the runs", "which runs are there", "show the runs of December". Lists each run with its testcase counts and pass rate.
user-invocable: false
---

# List the runs of the results tree

A run is the folder `YYYY-MM-DD/HH-MM-SS` of the results tree, and its Allure results are
`YYYY-MM-DD/HH-MM-SS/allure-results`. The results tree is local, or on S3. A script lists
the runs with the testcase counts and the pass rate of each, one page at a time, from the
newest run to the oldest. The counts of a page come from the published snapshot of the
run or its email JSON alone, and only for the runs of that page: the raw `*-result.json`
files are never downloaded for a listing, and a run without either shows `-`. Locally the
counts come from the email JSON of the run when it is there, else from its
`*-result.json` files. The agent parses no Allure file.

## Run

```bash
python <skill folder>/scripts/list_results.py [--date TEXT] [--dir PATH] [--page NUMBER] [--page-size NUMBER] [--source URL] [--bucket TEXT] [--prefix TEXT] [--endpoint URL] [--region TEXT]
```

Run the script from the folder in which the package is installed, so that it finds
`.allure-results-compare/config.json`. If `python` isn't found, try `python3` or `py -3`.
Quote each value for the shell.

On S3 the script lists the folders of the tree and then fetches the counts of the page's
runs, and this takes up to a minute over the network, and seconds when the counts are
already in the cache. Before you run the script, tell the user what it will do and how
long it takes, and name the source it will read: S3 or the local tree, by `SOURCE` of
the config, or by the one source it holds. The script prints its progress on stderr as
it goes; the error, when one comes, is the last line there.

## Map the request to options

| User says                                                        | Option                                       |
| ---------------------------------------------------------------  | -------------------------------------------- |
| "list the runs", no filter                                       | none                                         |
| "the runs of December", a date                                   | `--date TEXT`                                |
| a results folder in the request                                  | `--dir PATH`                                 |
| "the next page", "page 2"                                        | `--page NUMBER`                              |
| "a page of 10", "10 runs on a page"                              | `--page-size NUMBER`                         |
| "all runs on one page"                                           | `--page-size 0`                              |
| the results on S3, as `s3://bucket/prefix/` or `https://...`     | `--source URL`                               |
| the results on S3, as a bucket and a prefix                      | `--bucket TEXT --prefix TEXT`                |
| an endpoint or a region of an S3-compatible store in the request | `--endpoint URL`, `--region TEXT`            |

A filter is a text that the run ID contains, such as `--date 2026-12`. Pass it as the user
wrote it. An explicit `--dir` reads a local tree even when the config names S3; a source
together with `--dir` is an error. When the config holds both `RESULTS_DIR` and `S3_URL`
and the request names neither, the script stops with `source_ambiguous`: ask the user
which source to read, pass it with `dir=` or `source=`, and offer to set `SOURCE=local`
or `SOURCE=s3` with /allure-config, so that the question is settled for the next
requests too.

## Result

The script prints the table in Markdown. Show it as printed: don't shorten, reformat, or
summarize it unless the user asks. You may add one sentence after it. The table is sorted
from the newest run to the oldest, one page at a time, 25 runs on a page by default; the
footer names the page and the way to the next one. The two newest runs of the tree are
the pair that a comparison takes by default; when the user asks what changed, follow
allure-results-compare. An error comes as one JSON object on stderr with exit status
1; report its `message` and the remedy it names.

| Result                                      | Say                                                                                                  |
| -----------------------------------------   | --------------------------------------------------------------------                                 |
| The table of runs                           | Show it as printed.                                                                                  |
| `No run matches ...`                        | Say that nothing matched. Offer to list every run without the filter.                                |
| `The results tree holds no runs yet.`       | Say so, and name the folder the message shows.                                                       |
| `results_dir_missing`                       | Set `RESULTS_DIR` with allure-config-manage, or give `--dir`.                                        |
| `config_missing`                            | Run /allure-config to create the config.                                                             |
| `source_ambiguous`                          | The config holds both sources. Ask which one to read, and offer to set `SOURCE` with /allure-config. |
| `s3_access_denied`                          | Say that S3 refused the request, and check the credentials with the user.                            |
| `s3_not_found` or `s3_endpoint_unreachable` | Name the source the message shows, and check the URL, the endpoint, and the network with the user.   |
