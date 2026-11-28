"""Append-only JSONL journal. Every decision (taken or not), every fill, every mark.
The nightly review reads only this file, so it can be replayed byte-for-byte."""
from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Iterator


def _default(o: Any):
    if is_dataclass(o):
        return asdict(o)
    if isinstance(o, Enum):
        return o.value
    raise TypeError(type(o))


class Journal:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, kind: str, ts_ms: int, **data: Any) -> None:
        with self.path.open("a") as f:
            f.write(json.dumps({"kind": kind, "ts_ms": ts_ms, **data}, default=_default, sort_keys=True) + "\n")

    def read(self) -> Iterator[dict]:
        if not self.path.exists():
            return
        with self.path.open() as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
