# DDRS bulk-usage — module overview

Data map, QA questions, and commands for the `ddrs-bulk-usage` package.  
Short user guide: [user-guide.md](user-guide.md). Workflow depth: [MODULE-WORKFLOW.md](MODULE-WORKFLOW.md). Architecture:
[AGENT-DESIGN.md](AGENT-DESIGN.md).

---

## Data sources (explicit)

One slash **`/ddrs-compose-bulk-workbook`**, but **different input branches**. Do not mix up three file types.

| Branch | File | Required | Used by | Provides |
|--------|------|----------|---------|----------|
| **A — Design-first** | `Rate_plan_Configuration_*.xlsx` | **Yes** (target ATP3 path) | `discover-suites`, compose strategies | Suites by `Eventclass` / `RatingElement` / `Costcode`; workbook rows; ER from design tables (`rate-plan-*` profiles) |
| **B — Event type catalog** | `EventTypeDefinition_*.xlsx` (sheet `C_EventType`) | No | `init-filters`, `scope-preview`, layer-1 **Event types** in `bulk-rating-filters.md` | **Product** name list (Mobile Voice, SMS, …); enriches inventory and allow/exclude; **not** the only suite source |
| **C — QA matrix import** | Custom xlsx with sections and price column (legacy: `Rating catalog TC's`) | No | Only **`discover-suites --catalog`** | `qa-catalog-section` profiles: **copy** rows/ER from matrix, **not** generation from rate plan |
| **D — Ready workbook** | Filled `input/*.xlsx` | No | `ddrs.pyz validate` / run | Skip compose; import/supplement scenario, not design pipeline |

**Auto-pick B:** if `--event-catalog` is omitted, CLI looks for `EventTypeDefinition*.xlsx` / `EventType*.xlsx` **in the same folder** as the rate
plan (`auto_event_catalog_path`).

**Discover without B:** suites still come from **rate plan structure** (`rate_plan_discover._SUITE_RULES`). Catalog B strengthens scope and filters.

**Do not require in repository:** legacy `Rating catalog TC's.xlsx`, `build-*.js`, `ddrs-project.json` before first discover — see AGENT-DESIGN §2.6.

### Workbook columns vs catalogs

| xlsx field | Compose source (branch A) | Link to EventTypeDefinition |
|------------|---------------------------|----------------------------|
| **`USAGE TYPE`** | `er_profile.usage_type` + `family.json` `usage_types` (e.g. `Voice MT`, `International Voice`) | **Runner** name, not a catalog row copy |
| **`EVENT TYPE`** | `er_profile.event_type` (often `Voice`, `SMS`) | Short row label; **not** necessarily «Mobile Voice» from B |
| **Product event types (scope)** | Allow/exclude in MD + catalog B merge + rate plan `Eventclass` | Used to **include/exclude** suites and inventory |

---

## Diagram: module flow (compose → adapt → run)

Nodes with border **`{...}`** — user question or confirmation. Rectangles — agent/tool action. Parallel input branches merge at discover/compose.

```mermaid
flowchart TB
  subgraph inputs["Inputs"]
    RP["Rate_plan_Configuration.xlsx<br/><b>required</b> for design-first"]
    ETD["EventTypeDefinition.xlsx<br/>optional; auto beside rate plan"]
    QCAT["QA matrix xlsx<br/>--catalog only"]
    READY["Ready input.xlsx<br/>branch D — no compose"]
    ENV["environment-configuration/*.json"]
    SEAG["Seagull + shared-ddrs/bulk"]
    CANON["tests-ddrs/ canonical<br/>read-only / promote"]
  end

  subgraph slash_compose["Slash: /ddrs-compose-bulk-workbook"]
    GATE_REPO{"Repo ready?<br/>pyz + tests-ddrs<br/>or --soft-repo-gate"}
    CMD_W["ddrs_compose check-repo<br/>ensure-workspace"]
    CMD_INIT["init-filters<br/>bulk-rating-filters.md"]
    QA_INTENT["QA writes ## QA intent<br/>scope + ER in prose"]
    CMD_DISC["discover-suites --rate-plan --force<br/>opt. --event-catalog / auto<br/>opt. --catalog QA matrix"]
    ART_PLAN["ddrs-project.json<br/>suites-draft.md<br/>family blueprints<br/>scope-inventory.md"]
    AGENT_COMPILE["Agent: show-qa-intent<br/>apply-compiled<br/>preview-er-sample<br/>stamp-compiled-metadata"]
    GATE_ER{"Confirm<br/>ER mapping / samples?"}
    CMD_PREVIEW["scope-preview --qa-checklist"]
    CMD_FVAL["filters-validate --rate-plan"]
    GATE_SCOPE{"<b>QA approves scope</b><br/>in chat?"}
    GATE_ROWS{"Rows &gt; ~200?<br/>choose full / shorten"}
    CMD_COMPOSE["compose-suites --approve-scope<br/>opt. row-selection / soft gate<br/>subscriber apply + seed"]
    ART_XLSX["sandbox input/*.xlsx<br/>compose-report.md"]
    CMD_VAL["ddrs.pyz validate<br/>each book"]
    HANDOFF["handoff.md"]
    SUB_BIND["subscriber-bindings.json"]
    CMD_SUB["apply-subscribers<br/>one or --all"]
  end

  subgraph slash_adapt["Slash: /ddrs-adapt-template"]
    GATE_ADAPT{"Need adapt?<br/>empty values / OCS 5xxx"}
    GATE_LOG{"Reference trace<br/>successful Seagull log?"}
    DIFF["ddrs_decode + diff tpl vs log"]
    GATE_DIFF{"Confirm table<br/>Add/Change/Remove?"}
    CMD_ADAPT["Edit scenario.xml.tpl<br/>family.json values"]
    CMD_VAL2["validate + run --dry-run"]
  end

  subgraph slash_run["Slash: /ddrs-run-bulk-workbook"]
    GATE_RUN{"Real run<br/>on OCS?"}
    CMD_DRY["ddrs.pyz run --dry-run"]
    CMD_RUN["ddrs.pyz run + Seagull"]
    ART_RES["*.result.xlsx<br/>Allure ddrs-results/"]
  end

  subgraph promote["Promote optional"]
    GATE_PROM{"Explicit<br/>promote?"}
    COPY["input/ shared-ddrs/<br/>→ tests-ddrs/"]
  end

  RP --> CMD_DISC
  ETD --> CMD_DISC
  ETD --> CMD_INIT
  QCAT --> CMD_DISC
  CANON --> CMD_DISC

  GATE_REPO -->|full or soft| CMD_W
  CMD_W --> CMD_INIT
  CMD_INIT --> QA_INTENT
  QA_INTENT --> CMD_DISC
  CMD_DISC --> ART_PLAN
  ART_PLAN --> AGENT_COMPILE
  AGENT_COMPILE --> GATE_ER
  GATE_ER -->|yes| CMD_PREVIEW
  GATE_ER -->|rebuild| AGENT_COMPILE
  CMD_PREVIEW --> CMD_FVAL
  CMD_FVAL --> GATE_SCOPE
  GATE_SCOPE -->|no| QA_INTENT
  GATE_SCOPE -->|yes| GATE_ROWS
  GATE_ROWS --> CMD_COMPOSE
  CMD_COMPOSE --> ART_XLSX
  ART_XLSX --> SUB_BIND
  SUB_BIND -->|optional re-apply| ART_XLSX
  ART_XLSX --> CMD_VAL
  CMD_VAL --> HANDOFF
  HANDOFF --> CMD_SUB
  CMD_SUB --> ART_XLSX

  READY --> CMD_VAL
  HANDOFF --> GATE_ADAPT
  ART_XLSX --> GATE_ADAPT
  GATE_ADAPT -->|yes| GATE_LOG
  GATE_LOG --> DIFF --> GATE_DIFF
  GATE_DIFF --> CMD_ADAPT --> CMD_VAL2
  GATE_ADAPT -->|no| GATE_RUN
  CMD_VAL2 --> GATE_RUN

  GATE_RUN -->|dry| CMD_DRY
  GATE_RUN -->|live| CMD_RUN
  ENV --> CMD_RUN
  SEAG --> CMD_RUN
  CMD_DRY --> ART_RES
  CMD_RUN --> ART_RES

  HANDOFF --> GATE_PROM
  GATE_PROM -->|yes| COPY
  CANON --> COPY

  style GATE_ER fill:#fff4e6,stroke:#e67e22
  style GATE_SCOPE fill:#fff4e6,stroke:#e67e22
  style GATE_ROWS fill:#fff4e6,stroke:#e67e22
  style GATE_ADAPT fill:#fff4e6,stroke:#e67e22
  style GATE_LOG fill:#fff4e6,stroke:#e67e22
  style GATE_DIFF fill:#fff4e6,stroke:#e67e22
  style GATE_RUN fill:#fff4e6,stroke:#e67e22
  style GATE_PROM fill:#fff4e6,stroke:#e67e22
  style GATE_REPO fill:#fff4e6,stroke:#e67e22
```

---

## Diagram: discover + compose internals (branch A)

```mermaid
flowchart LR
  subgraph scan["Rate plan scan"]
    EC["Eventclass"]
    RE["RatingElement"]
    CC["Costcode"]
    SUM["RatePlanSummary"]
  end

  subgraph rules["rate_plan_discover"]
    RUL["_SUITE_RULES<br/>voice-intl, domestic, roaming,<br/>voice-mt, data, sms, …"]
    PROP["DesignSuiteProposal<br/>usage_types, design_filter,<br/>er_profile_body"]
  end

  subgraph optional_cat["Optional EventTypeDefinition"]
    LIST["list_event_types<br/>C_EventType"]
    MERGE["_merge_event_labels"]
    FILT["layer-1 Event types<br/>allow / exclude"]
  end

  subgraph sandbox_out["Sandbox"]
    FJ["shared-ddrs/bulk/*/family.json"]
    PROJ["design/ddrs-project.json"]
  end

  subgraph compose_in["compose-suites"]
    SEL["case_selection + row_filter<br/>effective_sampling"]
    STR["er strategies<br/>costcode-pulse / rating-band / intl"]
    ROWS["xlsx rows<br/>USAGE TYPE, EVENT TYPE,<br/>B, DURATION, EVENT COST ER"]
  end

  EC --> SUM
  RE --> SUM
  CC --> SUM
  SUM --> RUL
  LIST --> MERGE
  EC --> MERGE
  MERGE --> FILT
  FILT --> RUL
  RUL --> PROP
  PROP --> FJ
  PROP --> PROJ
  PROJ --> SEL
  SEL --> STR --> ROWS
```

---

## Slash commands (user)

| Slash | Purpose |
|-------|---------|
| `/ddrs-compose-bulk-workbook` | Rate plan → filters → discover → compose → validate (sandbox) |
| `/ddrs-adapt-template` | Seagull tpl / `family.json` for OCS (reference log) |
| `/ddrs-run-bulk-workbook` | validate, dry-run, run, Allure |

Skill **`ddrs-bulk-rating-scope`** — scope/ER rules **inside** compose; no separate slash.

---

## CLI `python -m ddrs_compose` (agent)

| Command | Role |
|---------|------|
| `check-repo` | Gate: `tools/ddrs/ddrs.pyz`, `tests-ddrs/`; `--soft-repo-gate` warns and exit 0 |
| `ensure-workspace` | Directories under `ddrs-bulk-usage/tests-ddrs/` |
| `init-filters` | Create `bulk-rating-filters.md`; optional `scope-inventory.md` |
| `discover-suites` | **Design-first:** `--rate-plan`, `--force`; optional `--event-catalog`, `--catalog` |
| `show-qa-intent` / `apply-compiled` / `preview-er-sample` / `stamp-compiled-metadata` | QA intent compile |
| `scope-preview` | Suite preview; `--qa-checklist` for chat |
| `filters-validate` | Blockers + sampling/ER warnings |
| `compose-suite` / `compose-suites` | Write xlsx; **`--approve-scope` required**; auto-apply + sync `subscriber-bindings.json` (default fill-empty; `--subscriber-bindings-sync-mode overwrite`); `--no-sync-*` / `--no-apply-*`; `--soft-repo-gate` skips runner validate in handoff |
| `apply-subscribers` | Patch subscriber columns after JSON/TDM changes; `--all` / `--workbook` / `--suite`; `--persist-plan` |
| `persist-compose-policy` | Save `row_selection` in MD after agreement |
| `list-event-types` | Names from EventTypeDefinition |
| `list-strategies` | Registered `er_profile.type` values |
| `compose-intl-voice` | Single intl book (debug / narrow scenario) |
| `workbook-diff` | Compare existing xlsx to new plan |
| `suite-discover` / `family-propose` | Legacy heuristics by event names (not main pipeline) |

Full examples: [tools/compose/README.md](../tools/compose/README.md).

---

## CLI `tools/ddrs/ddrs.pyz` (run)

| Command | Role |
|---------|------|
| `validate` | Bulk xlsx schema + families |
| `run` | Seagull + ECA; `.result.xlsx` + Allure |
| `xlsx-template` | Empty column template (optional before fill) |

---

## Where the agent asks QA (checklist)

| Stage | Question | Blocks progress? |
|-------|----------|------------------|
| Compose start | Path to rate plan; EventTypeDefinition / QA catalog? | No rate plan → design-first cannot start |
| After discover | Agree with suites in `suites-draft.md`? | Recommended before intent compile |
| QA intent (filters) | QA writes **prose** in sandbox `ddrs-bulk-usage/tests-ddrs/design/bulk-rating-filters.md`: **`## QA intent — scope`** (in/out of bulk) and **`## QA intent — ER`** with **`### <suite_id>`** per discover suite (how to compute **EVENT COST ER** and sampling). Not xlsx columns — layer 0 only; agent compiles to Event types / Per suite overrides. Template and field examples: [bulk-rating-filters.template.md](bulk-rating-filters.template.md), [bulk-rating-filters.example.md](bulk-rating-filters.example.md); layers: [bulk-rating-qa-scope-layers.md](bulk-rating-qa-scope-layers.md); ER map (prose vs Python): [ER-RECIPE-REFERENCE.md](ER-RECIPE-REFERENCE.md) | Needed for meaningful compiled; without it — defaults and `filters-validate` warnings |
| After `preview-er-sample` | ER samples look correct? | Recommended before compose |
| `scope-preview --qa-checklist` | Approve scope? | **Yes** — agent stops turn 1 here; user **yes** in chat required before compose. CLI `--approve-scope` only **after** that yes (not a substitute). |
| Before compose | Rows more than the threshold → `full` or `shorten`? | **Yes** — agent must ask; do not default to `full` |
| Adapt | Which family; reference log; diff Add/Change/Remove | No confirmed diff → no tpl edits |
| Run | Which xlsx, env; live OCS or dry-run | Live needs Seagull |
| Promote | Copy to canonical `tests-ddrs/`? | Only on explicit request |

---

## Sandbox vs canonical

```text
ddrs-bulk-usage/tests-ddrs/   ← default compose, discover, run
tests-ddrs/                   ← reference; promote only after review
```
