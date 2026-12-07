"""g2 工具包：把 g2 原子技能（g2_agent/skills/atoms.py）和导航（navigate_to）描述成 ToolSpec。

不手写任何规格：工具名和参数名取自 skills.atoms.ATOMS / ALLOWED_ARGS，说明和失败码取自
skills.instructions.SKILL_INSTRUCTIONS（模型在 A 轨看到的同一段文字）。实现是 g2_agent 子模块里的技能代码，
由 Agent2Act 启动器（g2_agent/tools/skills/a2a_skill_serve.py）执行；这里只提供规格，供 MCP 暴露、合约校验和菜谱使用。
"""
from __future__ import annotations

import re
from typing import Dict, List

from ..core.schemas import ToolSpec

ROBOT = "g2_crsb_90d"
_LINE = re.compile(r"^  ([a-z_]+): (.*)$")
_FAIL = re.compile(r"Failures?: ([^.]*)")
_CODE = re.compile(r"\b([a-z]+(?:_[a-z]+)+|blocked|slipped)\b")
NAVIGATE_ARGS = ("goal",)


def _descriptions(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in text.splitlines():
        m = _LINE.match(line)
        if m and m.group(1) not in out:
            out[m.group(1)] = m.group(2).strip()
    return out


def _failures(desc: str) -> tuple:
    codes: List[str] = []
    for chunk in _FAIL.findall(desc):
        chunk = re.sub(r"\([^)]*\)", "", chunk)          # 括号里是说明（如 inserted_m 字段），不是失败码
        for c in _CODE.findall(chunk):
            if c not in codes:
                codes.append(c)
    return tuple(codes)


def g2_tool_specs() -> List[ToolSpec]:
    from ..upstream import ensure_g2_on_path
    ensure_g2_on_path()
    from skills.atoms import ALLOWED_ARGS, ATOMS
    from skills.instructions import ATOM_LIST, SKILL_INSTRUCTIONS

    desc = _descriptions(SKILL_INSTRUCTIONS(True, True))
    specs = []
    for name in ATOM_LIST:                       # 模型看到的顺序；ATOM_LIST = navigate_to + ATOMS
        if name == "navigate_to":
            args = NAVIGATE_ARGS
        elif name in ATOMS:
            args = tuple(sorted(ALLOWED_ARGS[name]))
        else:
            raise ValueError(f"instructions list {name!r} but skills.atoms has no such atom")
        if name not in desc:
            raise ValueError(f"no description line for {name!r} in SKILL_INSTRUCTIONS")
        specs.append(ToolSpec(
            name=name, description=desc[name],
            parameters={"type": "object", "properties": {a: {} for a in args}, "additionalProperties": False},
            pack="g2", robots=(ROBOT,), failures=_failures(desc[name]),
            source="g2_agent/skills/atoms.py" if name != "navigate_to" else "g2_agent/navigation/navigator.py",
        ))
    return specs
