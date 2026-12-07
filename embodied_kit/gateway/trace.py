"""统一轨迹：TraceWriter 写 jsonl；skill_log_stats 读 g2 的 skill_log.jsonl，按技能统计执行 / 失败，
供准入测试与上线监控（learning/gate.py）使用。"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Dict, Iterable, Optional

from ..core.schemas import TraceEvent


class TraceWriter:
    def __init__(self, path: Optional[str | Path]):
        self.path = Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, kind: str, **payload) -> TraceEvent:
        ev = TraceEvent(wall=round(time.time(), 3), kind=kind, payload=payload)
        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(ev), ensure_ascii=False, default=str) + "\n")
        return ev


def _read_jsonl(paths: Iterable[str | Path]):
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue


def skill_log_stats(paths: Iterable[str | Path]) -> Dict[str, Dict[str, int]]:
    """{技能: {"executed": n, "failed": n, <失败码>: n}}，只数 event == "finished" 的行（每个原子操作一条）。"""
    out: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in _read_jsonl(paths):
        if row.get("event") != "finished":
            continue
        skill = row.get("skill") or row.get("name") or "?"
        result = row.get("result", "?")
        out[skill][result] += 1
        if result == "failed" and row.get("reason"):
            out[skill][str(row["reason"])] += 1
    return {k: dict(v) for k, v in out.items()}
