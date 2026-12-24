# The ADR records of this repository

This repository keeps its architecture decisions as numbered records in this directory. Each record states one
decision as numbered rules (R1, R2, and so on) that a change to the governed code is checked against.

The records follow the format of the adr-authoring skill. The full procedure for checking a change against the
rules is the `Checking a change` section of that skill: load the skill when you work on a change under a governed
path.

## Which records bind a change

Accepted records bind a change. Proposed, Rejected, and Superseded records do not bind, and a change is not
reported against their rules. A change that a Proposed rule would fail under every reading is reported as
`would violate` all the same, so that the team sees the conflict before the record is accepted.

## Layers

A change touches a layer when it adds, changes, or removes a file under the layer's paths. A change to a file that
no layer covers, and that the list below does not name as belonging to no layer, extends a layer.

| Layer | Paths | Governed by |
| --- | --- | --- |
| Package scripts | `agent-packages/*/.apm/skills/*/scripts/*.py` | The rules on task scripts |
| Package manifests | `agent-packages/*/apm.yml` | The rules on package manifests |
| Usage package | `agent-packages/agent-usage/**` | The rules on the recorder |
| Collector | no code in this repository | The rules on the collector |

Paths that belong to no layer while no rule constrains them: `docs/`, `.github/`, the repository-root files, and
`agent-packages/*/tests/`. Tests beside the code they test belong to the layer of that code, and `docs/design/`
belongs to no layer.

## What the agent that writes governed code reads

In each record that governs the change: the Terms, the Rules, the Confirmation, and the Implementation notes.
Anything that no rule states is the implementer's choice. Records outside those sections, such as the Justification
and the Alternatives, explain the decision and add no requirement.

## The trailers

Every change that touches a governed path ends its commit message and its pull request description with the two
trailers. `Implements` names every rule of a binding record that the change brings, and may also name a rule of a
Proposed record about the code the change adds, because the code often lands before its record is accepted.
`Defers` names each rule the change leaves out, with the existing issue or pull request that will bring it. A
change that brings no rule and leaves none out carries neither trailer.

```text
Implements: ADR-0001 R1, R3
Defers: ADR-0001 R9 to <issue>
```

Where a record has no numbered rules yet, the report of a change against it says `unchecked`, and the record gains
rules before its code merges.
