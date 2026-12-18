---
name: allure-list-results
description: Use only when the user types /allure-list-results. Lists the runs of the results tree of Allure, newest first, one page at a time, with their testcase counts and pass rate.
disable-model-invocation: true
argument-hint: "[date=<text>] [dir=<path>] [page=<number>] [page-size=<number>] [source=<url>] [bucket=<text>] [prefix=<text>] [endpoint=<url>] [region=<text>] | help"
metadata:
  opencode/autoinvoke: "false"
---

# /allure-list-results

A command frontend for [allure-results-list](../allure-results-list/SKILL.md). It reads the
user's arguments literally and runs the script that skill describes; the output and the
errors stay there. For an ordinary request in plain language ("which runs are there"),
follow allure-results-list directly instead.

## Arguments

```text
/allure-list-results [date=<text>] [dir=<path>] [page=<number>] [page-size=<number>] [source=<url>] [bucket=<text>] [prefix=<text>] [endpoint=<url>] [region=<text>]
```

| Argument             | Meaning                                                                               |
| -----------------    | --------------------------------------------------------------------------------      |
| none                 | List the first page of runs, newest first.                                            |
| `date=<text>`        | Keep the runs whose ID contains this text, such as `date=2026-12`.                    |
| `dir=<path>`         | The local results tree. Default: `RESULTS_DIR` of the config.                         |
| `page=<number>`      | The page of the list, 1-based. Default: 1.                                            |
| `page-size=<number>` | The runs of one page; 0 shows every run. Default: `PAGE_SIZE` of the config, else 25. |
| `source=<url>`       | The results on S3, `s3://bucket/prefix/` or `https://host/bucket/prefix/`.            |
| `bucket=<text>`      | The bucket on S3, instead of `source=`.                                               |
| `prefix=<text>`      | The key prefix of the results in the bucket.                                          |
| `endpoint=<url>`     | The endpoint of an S3-compatible store. Default: AWS S3.                              |
| `region=<text>`      | The region of the bucket. Default: the environment, else `us-east-1`.                 |

Put a value with spaces in double quotes. An explicit `dir=` reads a local tree even when
the config names S3; a `source=` or `bucket=` together with `dir=` is an error.

## Behavior

- When the only argument is `help`, `--help`, `-h`, or `?`, run no script. Print the usage
  from the "Arguments" section above, the syntax line and the table of arguments, and
  nothing else.
- Map `date=`, `dir=`, `page=`, `page-size=`, `source=`, `bucket=`, `prefix=`,
  `endpoint=`, and `region=` to `--date`, `--dir`, `--page`, `--page-size`, `--source`,
  `--bucket`, `--prefix`, `--endpoint`, and `--region`.
- When an argument can't be parsed unambiguously, or one is unknown, run nothing. Reply
  with the corrected command and let the user send it or change it.
- Run the script, and show its output as allure-results-list describes. Report the errors
  as it describes.
