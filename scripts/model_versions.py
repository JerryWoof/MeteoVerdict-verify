"""Which model a ledger row belongs to (rule R11), standard library only.

The ledger's ``model_version`` is used as it is, so a new value (a new model) is scored on its own
without any change here. ``register/model-versions.json`` lists the cases where one ledger value
covered two models; the rows from the split on get the split's ``label``. Ledger rows are not changed.
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "register" / "model-versions.json"


def load_splits(path: Path = DEFAULT) -> list[dict]:
    if not path.exists():
        return []
    return sorted(json.loads(path.read_text(encoding="utf-8"))["splits"], key=lambda s: s["from_issue_time"])


def label(row: dict, splits: list[dict]) -> str:
    """The scoring version of an ``ok`` row. Times are ISO-8601 ``Z`` strings, so they sort as text."""
    version = row.get("model_version") or "unknown"
    issued = row.get("issue_time") or row["snapshot_time"]
    out = version
    for split in splits:
        if split["ledger_model_version"] == version and issued >= split["from_issue_time"]:
            out = split["label"]
    return out
