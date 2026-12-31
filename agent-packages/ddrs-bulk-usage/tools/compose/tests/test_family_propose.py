# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import json
from pathlib import Path

from ddrs_compose.family_propose import propose_families


def test_propose_with_existing(tmp_path: Path) -> None:
    bulk = tmp_path / "bulk" / "voice-international"
    bulk.mkdir(parents=True)
    (bulk / "family.json").write_text(
        json.dumps({"kind": "voice", "mt": False, "variants": {}}),
        encoding="utf-8",
    )
    props = propose_families(["Mobile Voice"], tmp_path / "bulk")
    intl = next(p for p in props if p.folder == "voice-international")
    assert intl.status == "existing"
