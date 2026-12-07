"""L3 知识：SKILL.md 技能文档的目录（catalog.json）与按机器人 / 运行方式的筛选。

- skills/g2/robot-interface/SKILL.md：由 scripts/gen_g2_skill_doc.py 从 g2_agent 子模块的 skills/instructions.py
  生成。instructions.py 是唯一来源（保证 A 轨提示词逐字不变），测试检查两者一致。
- skills/rax/...：rax 的通用技能原样引入（Apache-2.0，见 third_party/rax/）。它们是 Jinja 模板，
  渲染由 v1 的 workspace 生成器负责；目录里标明 rendered=false。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

KNOWLEDGE_DIR = Path(__file__).resolve().parent
CATALOG = KNOWLEDGE_DIR / "catalog.json"


@dataclass(frozen=True)
class SkillDoc:
    id: str                     # g2/robot-interface、rax/task/manual-robot-control …
    path: str                   # 相对 knowledge/ 的 SKILL.md 路径
    robots: Tuple[str, ...]
    runtimes: Tuple[str, ...]
    source: str
    rendered: bool              # False = 需要 workspace 生成器渲染的 Jinja 模板

    def applies_to(self, robot: str, runtime: str) -> bool:
        return ("*" in self.robots or robot in self.robots) and ("*" in self.runtimes or runtime in self.runtimes)

    def text(self) -> str:
        return (KNOWLEDGE_DIR / self.path).read_text(encoding="utf-8")


def load_catalog() -> List[SkillDoc]:
    raw = json.loads(CATALOG.read_text(encoding="utf-8"))
    return [SkillDoc(id=s["id"], path=s["path"], robots=tuple(s["robots"]), runtimes=tuple(s["runtimes"]),
                     source=s["source"], rendered=bool(s["rendered"])) for s in raw["skills"]]


def get(skill_id: str) -> SkillDoc:
    for s in load_catalog():
        if s.id == skill_id:
            return s
    raise KeyError(f"unknown skill doc {skill_id!r}")


def select(robot: str, runtime: str) -> List[SkillDoc]:
    return [s for s in load_catalog() if s.applies_to(robot, runtime)]


def frontmatter(text: str) -> dict:
    """读 SKILL.md 开头 --- 之间的 name / description（忽略 Jinja 语句行，取第一次出现的值）。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.lstrip().startswith("{%"):
            continue
        key, sep, val = line.partition(":")
        if sep and key.strip() in ("name", "description", "robots", "runtimes") and key.strip() not in out:
            out[key.strip()] = val.strip()
    return out
