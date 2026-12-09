"""L4 大脑（运行方式）。所有运行方式共享同一组输入：会话（机器人 + 环境）、任务、工具合约、知识。

可运行（G2，经 sim_self A 轨入口；选法 = Agent2Act 配置，hierarchical / code_policy 由配置旁的 .runtime.json 开启）：
  step_policy   Agent2Act 逐步决策 + 原子技能（现有 A 轨）；SayCan / Inner Monologue 一类
  hierarchical  分层规划-执行：Gemini-4 拆子任务、看图核验，A 轨规划器执行；Gemini Robotics-ER / Hi Robot / AgentVLA 一类
  code_policy   代码生成：模型写调用原子技能的程序，出错重写；Code as Policies / ProgPrompt 一类
实现在 g2_agent/runtimes/（评测时 sim_self 只加载 g2_agent），这里登记与选用。
计划中：coding_agent（rax 式编码 agent，v1）、controller（冻结控制器，v1）、vla_only（v2）。计划中的只登记，不能启动。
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
    implementation: str = ""
    sidecar_runtime: str = ""   # g2_agent 配置旁 .runtime.json 里的 runtime 值（step_policy 没有）
    lineage: tuple = ()         # 业界对应的 agent


RUNTIMES: Registry[RuntimeInfo] = Registry("runtime")
for _r in (
    RuntimeInfo("step_policy", "available", "v0",
                "Agent2Act decides every step and calls atomic skills (A track)",
                "g2_agent/tools/skills/a2a_skill_serve.py", "", ("SayCan", "Inner Monologue")),
    RuntimeInfo("hierarchical", "available", "v1",
                "a planner model splits the task into subtasks and verifies each from images; the A-track planner "
                "executes them with atomic skills",
                "g2_agent/runtimes/hierarchical.py", "hierarchical",
                ("Gemini Robotics-ER", "Hi Robot", "AgentVLA")),
    RuntimeInfo("code_policy", "available", "v1",
                "a model writes a program that calls atomic skills (point / check through a vision model) and "
                "rewrites it on errors",
                "g2_agent/runtimes/code_policy.py", "code_policy", ("Code as Policies", "ProgPrompt")),
    RuntimeInfo("coding_agent", "planned", "v1",
                "Claude Code / Codex explore through MCP tools, keep memory and write controllers (rax harness)",
                "third_party/rax", "", ("RAX", "ASPIRE", "Voyager")),
    RuntimeInfo("controller", "planned", "v1", "a frozen controller.py:main(ctx) plays the episode alone"),
    RuntimeInfo("vla_only", "planned", "v2", "an end-to-end VLA adapter drives the robot"),
):
    RUNTIMES.register(_r.name, _r)

A2A_RUNTIMES = ("step_policy", "hierarchical", "code_policy")     # 经 Agent2Act 配置选用的运行方式
