"""菜谱：组装一个 agent = 运行方式 + 机器人 + 工具 + 技能文档 + 模型 + 是否学习。一个 JSON 文件一份菜谱。

validate() 检查菜谱引用的东西都存在（运行方式已登记、机器人规格已生成、工具能解析、技能文档在目录里、
Agent2Act 配置文件在 g2_agent 子模块里存在）。agent2act_config 写相对 g2_agent 根目录的路径。计划中运行方式的菜谱可以登记，但 runnable 为 False。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from .. import knowledge
from ..embodiments import load_spec
from ..runtimes import A2A_RUNTIMES, RUNTIMES
from ..tools import resolve
from ..upstream import g2_root

RECIPE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Recipe:
    name: str
    description: str
    runtime: str
    robot: str
    tools: List[str]
    skills: List[str]
    model: Dict[str, Any] = field(default_factory=dict)
    agent2act_config: str = ""
    learning: Dict[str, Any] = field(default_factory=dict)

    @property
    def runnable(self) -> bool:
        return RUNTIMES.get(self.runtime).status == "available"


def load(name: str) -> Recipe:
    path = RECIPE_DIR / f"{name}.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    d.pop("_doc", None)
    return Recipe(**d)


def names() -> List[str]:
    return sorted(p.stem for p in RECIPE_DIR.glob("*.json"))


def validate(r: Recipe, check_tools: bool = True) -> List[str]:
    """check_tools=False：不加载工具包（g2 工具包需要 numpy / scipy；ekit 命令行只用标准库的 python3 时用）。"""
    problems = []
    if r.runtime not in RUNTIMES:
        problems.append(f"unknown runtime {r.runtime!r}")
    try:
        load_spec(r.robot)
    except KeyError as e:
        problems.append(str(e))
    try:
        for t in (resolve(r.tools) if check_tools else []):
            if not t.applies_to(r.robot, r.runtime):
                problems.append(f"tool {t.name} does not apply to {r.robot}/{r.runtime}")
    except KeyError as e:
        problems.append(str(e))
    for s in r.skills:
        try:
            doc = knowledge.get(s)
            if not doc.applies_to(r.robot, r.runtime):
                problems.append(f"skill doc {s} does not apply to {r.robot}/{r.runtime}")
        except KeyError as e:
            problems.append(str(e))
    if r.runtime in A2A_RUNTIMES:
        cfg = g2_root() / r.agent2act_config if r.agent2act_config else None
        if cfg is None:
            problems.append(f"{r.runtime} needs agent2act_config")
        elif not cfg.exists():
            problems.append(f"agent2act_config {r.agent2act_config} not found under {g2_root()}")
        else:
            side = cfg.with_name(cfg.stem + ".runtime.json")
            want = RUNTIMES.get(r.runtime).sidecar_runtime
            got = json.loads(side.read_text())["runtime"] if side.exists() else ""
            if got != want:
                problems.append(f"{cfg.name}: .runtime.json says {got or 'nothing'}, recipe runtime needs {want or 'none'}")
    return problems
