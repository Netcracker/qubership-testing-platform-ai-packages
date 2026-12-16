# The search for business identifiers as a diagram

The diagrams show the same walk as [search-business-identifiers.md](search-business-identifiers.md): the first one is
a run of `run_tests.py` with `--yes`, with the requests that the script sends to GitLab and to the orchestrator; the
second one is the state of the search, which the result reports as `discovery.reached`.

## The requests of a run

```mermaid
sequenceDiagram
    autonumber
    participant A as Agent
    participant S as run_tests.py
    participant G as GitLab API
    participant O as Orchestrator

    A->>S: run_tests.py [--set ...] without --yes
    Note over S: reads .atp-assistant/config.json: variables,<br/>ORCHESTRATOR_URL, DOWNSTREAM_STAGE,<br/>RUN_ID_PATTERN, BUSINESS_ID_PATTERNS
    S-->>A: the variables and the plan of the search (discovery)
    A->>A: shows the variables, asks to confirm
    A->>S: run_tests.py [--set ...] --yes
    Note over S: with BUSINESS_IDS_AS_LINKS, reads the environment<br/>configuration file of the test repository first:<br/>GET /api/v4/projects/{repo}/repository/files/{path}/raw?ref={branch}
    S->>G: POST /api/v4/projects/{project_id}/pipeline
    G-->>S: pipeline id, status, web_url
    S-->>A: "Pipeline {id} started: {url}"
    loop while the pipeline runs
        S->>G: GET /api/v4/projects/{project_id}/pipelines/{pipeline_id}
        G-->>S: the status of the pipeline
        Note over S,O: one round of the search every DISCOVERY_INTERVAL (5 s)<br/>until the run ID is known, then DISCOVERY_SLOW_INTERVAL (15 s)
        Note over S,O: with ATP_APPLICATION_VERSION in the variables, the run list of the<br/>orchestrator is read first: GET /atp3/api/v1/runs, and the newest run<br/>that started after the pipeline, whose image holds the version, is adopted.<br/>"Run {id} found via the orchestrator", then "RUNNER {url}"
        S->>G: GET /api/v4/projects/{project_id}/pipelines/{pipeline_id}/bridges?per_page=100
        G-->>S: the bridge jobs
        Note over S: reached = downstream_pipeline:<br/>the first bridge that names a downstream pipeline.<br/>Without a bridge job, the child is looked for in the logs of the<br/>parent jobs, then among the newest pipelines of the project<br/>that have a job in DOWNSTREAM_STAGE, once every 30 s
        S->>G: GET /api/v4/projects/{downstream_project}/pipelines/{downstream_id}/jobs?per_page=100
        G-->>S: the jobs of the downstream pipeline
        Note over S: reached = job: the job with the lowest id<br/>in the stage DOWNSTREAM_STAGE
        S->>G: GET /api/v4/projects/{downstream_project}/jobs/{job_id}/trace
        G-->>S: the log of the job (404 means not yet)
        Note over S: reached = run_id: RUN_ID_PATTERN takes the run ID.<br/>"Run {id} found in the job log", then "RUNNER {url}"
        S->>O: GET /atp3/api/v1/runs/{run_id}/logs?tail_lines=5000
        O-->>S: the log of the runner (404 means not yet)
        Note over S: reached = runner_log: BUSINESS_ID_PATTERNS take the values.<br/>"FOUND {name}={value}", and "LINK {name}={value} {url}" with the links
    end
    S-->>A: the final JSON result on stdout
    A->>A: reports every RUNNER, FOUND, and LINK at once,<br/>and the final table from the result
```

A round of the search goes down the chain as far as the data allows. The sequence above shows a full round; a real
round repeats the steps whose data is not there yet, and HTTP 404 on a step that reads a log means that the log does
not exist yet. The status request and the rounds run side by side, and a problem with the search does not stop the
wait for the pipeline. When the script ends, for any reason, the search ends with it, and the result carries what
the search found by then.

## The states of the search

The states are the values of `discovery.reached`, the last step that worked. The search ends by never starting, by
stopping, or by the pipeline ending.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> off: ORCHESTRATOR_URL is not set in the config
    off --> [*]: discovery.enabled = false.<br/>Nothing is searched, and the result says so.
    [*] --> start: the pipeline is started with --yes
    start --> downstream_pipeline: GET pipelines/{pipeline_id}/bridges?per_page=100.<br/>A bridge job names the downstream pipeline, or, without one,<br/>the URL in a job log or the newest pipeline with the stage.
    start --> run_id: With ATP_APPLICATION_VERSION in the variables, the run list of the<br/>orchestrator names the run: the newest run that started after the<br/>pipeline, whose image holds the version. No GitLab step.
    downstream_pipeline --> job: GET pipelines/{downstream_id}/jobs?per_page=100.<br/>The first job of the stage DOWNSTREAM_STAGE.
    job --> run_id: GET jobs/{job_id}/trace.<br/>RUN_ID_PATTERN matches the log of the job.
    run_id --> runner_log: GET ORCHESTRATOR_URL/atp3/api/v1/runs/{run_id}/logs?tail_lines=5000.<br/>The runner log is read.
    runner_log --> runner_log: The next round takes new values of<br/>BUSINESS_ID_PATTERNS and reports each as FOUND.
    start --> stopped: DISCOVERY_TIMEOUT passes, or 5 requests fail in a row
    downstream_pipeline --> stopped: DISCOVERY_TIMEOUT passes, or 5 requests fail in a row
    job --> stopped: DISCOVERY_TIMEOUT passes, or 5 requests fail in a row
    run_id --> stopped: DISCOVERY_TIMEOUT passes, or 5 requests fail in a row
    runner_log --> stopped: DISCOVERY_TIMEOUT passes, or 5 requests fail in a row
    stopped --> [*]: discovery.stopped = timeout or errors, and<br/>discovery.message says why. The result may be incomplete.
    runner_log --> [*]: the pipeline ends, and the result holds found<br/>(and links). Nothing is searched anymore.
```

`reached` is the last step that worked: `start` before anything is found, then `downstream_pipeline`, `job`,
`run_id`, and `runner_log`. The agent keeps three cases apart in the final answer: no search is configured
(`discovery.enabled` is false), the runner log was not reached (`Identifiers` says `<not searched>`), and the runner
log was read (`Identifiers` says `<none>` when nothing was found in it). The search never stops the wait for the
pipeline, and the pipeline usually ends minutes after the last identifier was found.
