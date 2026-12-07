"""L4 大脑（运行方式）。所有运行方式共享同一组输入：会话（机器人 + 环境）、任务、工具合约、知识。

v0 可运行：step_policy（Agent2Act 逐步决策 + g2 原子技能，即现有 A 轨）。
计划中：hierarchical（Gemini-4 规划 + 进度判断，v2）、coding_agent（rax 式编码 agent，v1）、
controller（冻结控制器，v1）、vla_only（v2）。计划中的运行方式只登记，不能启动。
"""
from __future__ import annotations

from dataclasses import dataclass

from ..core.registry import Registry


@dataclass(frozen=True)
class RuntimeInfo:
    name: str
    status: str            # available / planned
    phase: str             # 路线图阶段 v0 / v1 / v2
    description: str


RUNTIMES: Registry[RuntimeInfo] = Registry("runtime")
for _r in (
    RuntimeInfo("step_policy", "available", "v0",
                "Agent2Act decides every step and calls atomic skills (A track); "
                "launcher g2_agent/tools/skills/a2a_skill_serve.py"),
    RuntimeInfo("coding_agent", "planned", "v1",
                "Claude Code / Codex explore through MCP tools, keep memory and write controllers (rax harness)"),
    RuntimeInfo("controller", "planned", "v1", "a frozen controller.py:main(ctx) plays the episode alone"),
    RuntimeInfo("hierarchical", "planned", "v2",
                "Gemini-4 plans subtasks and judges progress; atomic skills (or admitted VLA tools) execute"),
    RuntimeInfo("vla_only", "planned", "v2", "an end-to-end VLA adapter drives the robot"),
):
    RUNTIMES.register(_r.name, _r)
