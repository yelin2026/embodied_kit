"""L2 工具：统一工具规格（ToolSpec，可直接转成 MCP 工具）与工具包注册。

工具包（pack）按需加载：g2（g2 原子技能 + 导航，需 numpy / scipy）；g1_tasks（G1 真机任务级能力：跟人行走）。
以后的感知、VLA 适配器等各自一个包。
"""
from __future__ import annotations

from typing import Callable, Dict, List

from ..core.registry import Registry
from ..core.schemas import ToolSpec

TOOLS: Registry[ToolSpec] = Registry("tool")
_PACK_LOADERS: Dict[str, Callable[[], List[ToolSpec]]] = {}
_LOADED: set = set()


def register_pack(name: str, loader: Callable[[], List[ToolSpec]]) -> None:
    _PACK_LOADERS[name] = loader


def load_pack(name: str) -> List[ToolSpec]:
    if name not in _PACK_LOADERS:
        raise KeyError(f"unknown tool pack {name!r} (known: {sorted(_PACK_LOADERS)})")
    specs = _PACK_LOADERS[name]()
    if name not in _LOADED:
        for s in specs:
            TOOLS.register(s.name, s)
        _LOADED.add(name)
    return specs


def resolve(patterns: List[str]) -> List[ToolSpec]:
    """菜谱里的工具写法：'g2.*' = 整个包，'g2.reach' = 单个工具。"""
    out: List[ToolSpec] = []
    for pat in patterns:
        pack, _, tool = pat.partition(".")
        specs = load_pack(pack)
        if tool in ("", "*"):
            out += specs
        else:
            match = [s for s in specs if s.name == tool]
            if not match:
                raise KeyError(f"tool {tool!r} not in pack {pack!r}")
            out += match
    return out


def _g2_loader():
    from .g2 import g2_tool_specs
    return g2_tool_specs()


def _g1_tasks_loader():
    from .g1_tasks import g1_task_tool_specs
    return g1_task_tool_specs()


register_pack("g2", _g2_loader)
register_pack("g1_tasks", _g1_tasks_loader)
