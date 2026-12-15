"""Evidence: one JSON line per item per run, a run summary, and the sent-items ledger."""

import json
import secrets
import sqlite3
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import CONTRACTS_VERSION

FORBIDDEN_KEYS = {"authorization", "api_key", "image_bytes", "image_b64"}


def new_run_id() -> str:
    return f"{datetime.now(UTC).strftime('%Y-%m-%dT%H-%M-%SZ')}_{secrets.token_hex(3)}"


class EvidenceWriter:
    def __init__(self, evidence_dir: Path, run_id: str, **versions: str):
        evidence_dir.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.path = evidence_dir / f"{run_id}.jsonl"
        self.summary_path = evidence_dir / f"{run_id}.summary.json"
        self.versions = {"contracts_version": CONTRACTS_VERSION, **versions}
        self.outcomes: Counter[str] = Counter()
        self.errors: Counter[str] = Counter()

    def write(self, item_id: str | None, outcome: str, stage: str, **fields: Any) -> dict:
        bad = FORBIDDEN_KEYS & {k.lower() for k in fields}
        if bad:
            raise ValueError(f"refusing to write secret/binary fields to evidence: {bad}")
        line = {
            "run_id": self.run_id,
            "item_id": item_id,
            "outcome": outcome,
            "stage": stage,
            "error_code": None,
            "error_detail": None,
            **fields,
            **self.versions,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
        self.outcomes[outcome] += 1
        if line["error_code"]:
            self.errors[str(line["error_code"])] += 1
        return line

    def close(self) -> dict:
        summary = {
            "run_id": self.run_id,
            "outcomes": dict(self.outcomes),
            "error_codes": dict(self.errors),
            "items": sum(self.outcomes.values()),
            **self.versions,
        }
        self.summary_path.write_text(json.dumps(summary, indent=2))
        return summary


class Ledger:
    """item_ids that reached the destination (201 or 409). Prevents paying for the LLM twice."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS sent (item_id TEXT PRIMARY KEY, classification_id TEXT,"
            " run_id TEXT, at TEXT)"
        )

    def ids(self) -> set[str]:
        return {r[0] for r in self._db.execute("SELECT item_id FROM sent")}

    def add(self, item_id: str, classification_id: str | None, run_id: str) -> None:
        self._db.execute(
            "INSERT OR IGNORE INTO sent VALUES (?, ?, ?, ?)",
            (item_id, classification_id, run_id, datetime.now(UTC).isoformat()),
        )
        self._db.commit()

    def close(self) -> None:
        self._db.close()
