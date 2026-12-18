---
name: allure-config-manage
description: Use when the user asks to show or change the config of the package, to set the results folder, the output folder, or the threshold, or to create the config, for example "show the config", "set the results folder to D:/allure/Results", "set the output folder", "raise the threshold".
user-invocable: false
---

# Show and change the config

The config of the package is `.allure-results-compare/config.json`, found from the working
directory up. A script shows it and changes its values, and creates it when there is none.

## Run

```bash
python <skill folder>/scripts/manage_config.py [--set KEY=value ...]
```

Run the script from the folder in which the package is installed, so that it finds or
creates the config there. If `python` isn't found, try `python3` or `py -3`. Quote each
value for the shell.

## Map the request to options

| User says                                   | Option                          |
| ------------------------------------------- | ------------------------------- |
| "show the config", no change asked          | none                            |
| "set the results folder to X"               | `--set RESULTS_DIR=X`           |
| "set the output folder to X"                | `--set OUTPUT_DIR=X`            |
| "set the threshold to 0.8"                  | `--set THRESHOLD=0.8`           |
| "the results are on S3 at s3://bucket/x/"   | `--set S3_URL=s3://bucket/x/`   |
| "set the S3 endpoint to X"                  | `--set S3_ENDPOINT=X`           |
| "set the S3 region to X"                    | `--set S3_REGION=X`             |
| "now work with the local tree"              | `--set SOURCE=local`            |
| "switch to S3"                              | `--set SOURCE=s3`               |

| Key           | Holds                                                                                    |
| ------------- | --------------------------------------------------------------------------------         |
| `RESULTS_DIR` | The results tree: the folder with the runs `YYYY-MM-DD/HH-MM-SS`.                        |
| `OUTPUT_DIR`  | The folder that receives the snapshots and the reports of a comparison.                  |
| `THRESHOLD`   | The Jaccard similarity below which two testcase sets count as unrelated. 0.7.            |
| `S3_URL`      | The results tree on S3: `s3://bucket/prefix/` or `https://host/bucket/prefix/`.          |
| `S3_ENDPOINT` | The endpoint of an S3-compatible store. Default: AWS S3.                                 |
| `S3_REGION`   | The region of the bucket. Default: the environment, else `us-east-1`.                    |
| `SOURCE`      | The current source of the runs: `local` or `s3`. Empty: the one source the config holds. |
| `PAGE_SIZE`   | The runs of one page of the list; 0 shows every run. Default: 25.                        |

Both sources may sit in the config at once, and `SOURCE` says which one the scripts read
by default. When the config holds both and `SOURCE` is empty, a script stops with
`source_ambiguous`, and you ask the user which source to read.

Set a folder to what the user gives, and don't complete it: the script doesn't check that
the folder exists. When the user asks to set the output folder without naming one, ask for
the folder first; don't pick one yourself. The credentials for S3 are not a part of the
config: they come from the environment (AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, with
the optional AWS_SESSION_TOKEN), or from `s3-credentials.json` next to the config.

## Result

The script prints the config in Markdown. Show it as printed: don't shorten, reformat, or
summarize it unless the user asks. You may add one sentence after it. The script checks all
values before it writes, so a wrong value changes nothing; an error comes as one JSON
object on stderr with exit status 1, and the report says its `message` and the remedy it
names.
