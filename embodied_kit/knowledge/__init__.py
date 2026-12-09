"""L3 知识：SKILL.md 技能文档的目录（catalog.json）与按机器人 / 运行方式的筛选。

- skills/g2/robot-interface/SKILL.md：由 scripts/gen_g2_skill_doc.py 从 g2_agent 子模块的 skills/instructions.py
  生成。instructions.py 是唯一来源（保证 A 轨提示词逐字不变），测试检查两者一致。
- 外部（external，子模块里原地登记，不复制）：
  rax 的通用技能（third_party/rax = yelin2026/rax main 的 agent_skills/ 里 task、coordination、perception/common、
  auto-research 四层，Apache-2.0）。它们是 Jinja 模板，渲染由 v1 的 workspace 生成器负责，目录里标明 rendered=false；
  robot_team_skill 里与机器人有关的 g1-follow-person。同仓库的 cloud-lab-access、git-account-routing 是开发运维用的，
  不登记（agent 在沙箱里，不该碰主机和凭据）。目录由 scripts/build_skill_catalog.py 生成。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

from ..core.schemas import robot_matches

KNOWLEDGE_DIR = Path(__file__).resolve().parent
REPO = KNOWLEDGE_DIR.parents[1]
CATALOG = KNOWLEDGE_DIR / "catalog.json"


@dataclass(frozen=True)
class SkillDoc:
    id: str                     # g2/robot-interface、rax/task/manual-robot-control、robot_team/g1-follow-person …
    path: str                   # SKILL.md 路径：内部的相对 knowledge/，外部（external）的相对仓库根目录
    robots: Tuple[str, ...]     # 机器人名或通配（g1_*）
    runtimes: Tuple[str, ...]
    source: str
    rendered: bool              # False = 需要 workspace 生成器渲染的 Jinja 模板
    external: bool = False      # True = 在子模块里（如 robot_team_skill/），开发包只登记

    def applies_to(self, robot: str, runtime: str) -> bool:
        return robot_matches(self.robots, robot) and ("*" in self.runtimes or runtime in self.runtimes)

    def file(self) -> Path:
        return (REPO if self.external else KNOWLEDGE_DIR) / self.path

    def text(self) -> str:
        return self.file().read_text(encoding="utf-8")


def load_catalog() -> List[SkillDoc]:
    raw = json.loads(CATALOG.read_text(encoding="utf-8"))
    return [SkillDoc(id=s["id"], path=s["path"], robots=tuple(s["robots"]), runtimes=tuple(s["runtimes"]),
                     source=s["source"], rendered=bool(s["rendered"]), external=bool(s.get("external", False)))
            for s in raw["skills"]]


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
