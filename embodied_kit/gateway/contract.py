"""会话的工具合约：发现和分发用同一份，绕过发现直接调用也会被拒（同 rax services/mcp_contract.py 的做法）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List

from ..core.schemas import ToolSpec


class ContractError(Exception):
    pass


@dataclass(frozen=True)
class Contract:
    phase: str                                   # exploration / formal / isolated …
    robot: str
    runtime: str
    tools: Dict[str, ToolSpec] = field(default_factory=dict)

    @staticmethod
    def build(phase: str, robot: str, runtime: str, specs: Iterable[ToolSpec]) -> "Contract":
        tools = {}
        for s in specs:
            if not s.applies_to(robot, runtime):
                raise ContractError(f"tool {s.name!r} does not apply to robot {robot!r} / runtime {runtime!r}")
            tools[s.name] = s
        return Contract(phase=phase, robot=robot, runtime=runtime, tools=tools)

    def names(self) -> List[str]:
        return sorted(self.tools)

    def check(self, name: str, args: dict, confirmed: bool = False) -> ToolSpec:
        """confirmed = 这一次调用已由现场的人确认（needs_confirmation 的工具必须有）。确认不能跨调用复用。"""
        spec = self.tools.get(name)
        if spec is None:
            raise ContractError(f"tool {name!r} is not available in this session")
        if spec.needs_confirmation and not confirmed:
            raise ContractError(f"{name}: moves the real robot and needs a person's confirmation for this call")
        if not isinstance(args, dict):
            raise ContractError(f"{name}: arguments must be an object")
        params = spec.parameters
        if params.get("additionalProperties") is False:
            extra = sorted(set(args) - set(params.get("properties", {})))
            if extra:
                raise ContractError(f"{name}: unknown arguments {extra}")
        missing = [k for k in params.get("required", []) if k not in args]
        if missing:
            raise ContractError(f"{name}: missing arguments {missing}")
        return spec

    def to_mcp(self) -> List[dict]:
        return [self.tools[n].to_mcp() for n in self.names()]
