"""g1_tasks 工具包：G1 真机的任务级能力。实现在 robot_team_skill 子模块里，开发包只登记规格。

现有：跟人行走（robot_team_skill/skills/g1-follow-person，v2.0 冻结版本，现场验证过）。
每个工具对应驱动脚本 scripts/g1.sh 的一个子命令；会让机器人动的（进入行走模式、跟随、部署、解锁）
标 needs_confirmation，网关在没有现场确认时拒绝。停止（follow_stop）永远放行。
流程、前提（遥控器锁定站立、龙门架、目标检查）和参考结果见该 skill 的 SKILL.md。
"""
from __future__ import annotations

from typing import List

from ..core.schemas import ToolSpec

SKILL = "robot_team_skill/skills/g1-follow-person"
DRIVER = "scripts/g1.sh"
ROBOTS = ("g1_*",)
RUNTIMES = ("coding_agent", "hierarchical")      # 需要执行命令、看锁定图片的运行方式

# (工具名, g1.sh 子命令, 参数 schema, 说明, moves_robot, needs_confirmation, 失败码)
_TOOLS = (
    ("follow_check", "check", {},
     "Read-only checks of cameras, grippers, relay and walking mode; after a robot restart it brings drivers and the "
     "relay up. Only 'walking mode' is expected to fail until the robot stands.", False, False, ("unreachable",)),
    ("follow_walk_mode", "walk", {},
     "Locked stand (fsm 4, set with the remote) -> walking mode. Refuses anything but fsm 4 and leans above 10 deg.",
     True, True, ("refused",)),
    ("follow_lock", "lock", {"out_jpg": {"type": "string"}},
     "Lock the person standing in front without moving; returns the lock dir and lock.jpg. Look at the picture: the "
     "box must be on the person centred in front, and the lock pitch must be 27-36 deg.", False, False,
     ("no_person",)),
    ("follow_rehearse", "rehearse", {"lock_dir": {"type": "string"}, "seconds": {"type": "number"}},
     "Same as follow_run but the robot does not move: tracking check with spoken cues.", False, False,
     ("lock_mismatch",)),
    ("follow_run", "run", {"lock_dir": {"type": "string"}, "seconds": {"type": "number"}},
     "Arm walking mode and follow the checked lock (default 60 s, 8 m travel cap); speaks READY / lost / refound / "
     "stopped cues and prints a summary (cycles, Hz, target seen %, turned deg).", True, True,
     ("walking_mode_refused", "lock_mismatch", "lost")),
    ("follow_stop", "stop", {}, "Stop the follower and the robot's walking now. Always allowed.", True, False, ()),
    ("follow_say", "say", {"text": {"type": "string"}, "rgb": {"type": "string"}},
     "Speak on the robot speaker and the operator Mac, and set the head LED colour.", False, False, ()),
    ("follow_unlatch", "unlatch", {},
     "Clear the relay safety latch after a tilt stop or restart, with the robot standing again; sends no motion.",
     False, True, ()),
    ("follow_deploy", "deploy", {},
     "Copy the frozen package to the GPU PC and the Jetson (keeps saved calibrations).", False, True,
     ("unreachable",)),
    ("follow_mock", "mock", {"seconds": {"type": "number"}},
     "Synthetic robot and scene on the GPU PC, no hardware.", False, False, ()),
)


def g1_task_tool_specs() -> List[ToolSpec]:
    specs = []
    for name, sub, props, desc, moves, confirm, fails in _TOOLS:
        args = " ".join("{" + k + "}" for k in props)
        specs.append(ToolSpec(
            name=name, description=desc,
            parameters={"type": "object", "properties": dict(props), "additionalProperties": False},
            pack="g1_tasks", robots=ROBOTS, runtimes=RUNTIMES, failures=fails, source=f"{SKILL}/{DRIVER}",
            moves_robot=moves, needs_confirmation=confirm, invoke=f"{DRIVER} {sub} {args}".strip(),
        ))
    return specs
