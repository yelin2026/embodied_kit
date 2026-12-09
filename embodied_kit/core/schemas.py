"""开发包的统一数据格式（设计文档第 4、5 节）。只依赖标准库，所有类型都能与 JSON 互转。

- RobotSpec：机器人由哪些部件组成、每个部件的关节（名字、限位、速度上限来自 URDF）、支持的指令粒度、相机。
- Action：一次动作 = 若干部件指令的组合。每个部件可用关节级（JointTargets，含灵巧手逐关节）或语义级指令。
- ToolSpec / ToolResult：工具规格（可直接转成 MCP 工具）与结果（失败只说明失败了什么，不说怎么改）。
- TraceEvent：统一轨迹事件。
"""
from __future__ import annotations

import fnmatch
import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

PART_KINDS = ("arm", "hand", "gripper", "base", "legs", "waist", "torso", "head")
GRANULARITIES = ("joint", "semantic")
HAND_COMMANDS = ("open", "close", "pinch", "power", "lateral")
FORCE_LEVELS = ("light", "medium", "firm")
BASE_MODES = ("velocity", "delta", "goal")


# ---------------------------------------------------------------- 机器人描述

@dataclass(frozen=True)
class Joint:
    name: str
    type: str                                  # revolute / prismatic / continuous
    lower: Optional[float] = None
    upper: Optional[float] = None
    velocity: Optional[float] = None           # URDF 速度上限（rad/s 或 m/s）
    effort: Optional[float] = None


@dataclass(frozen=True)
class Part:
    name: str                                  # left_arm / left_hand / base …
    kind: str                                  # PART_KINDS 之一
    joints: Tuple[str, ...] = ()               # 关节级指令的关节顺序
    granularity: Tuple[str, ...] = ("joint",)  # 该部件接受的指令粒度
    semantic_commands: Tuple[str, ...] = ()    # 语义级指令（手：open/close/pinch…；腿：stand/walk_to…）
    notes: str = ""

    def __post_init__(self):
        if self.kind not in PART_KINDS:
            raise ValueError(f"part {self.name}: kind {self.kind!r} not in {PART_KINDS}")
        bad = set(self.granularity) - set(GRANULARITIES)
        if bad or not self.granularity:
            raise ValueError(f"part {self.name}: bad granularity {self.granularity}")
        if "joint" in self.granularity and not self.joints:
            raise ValueError(f"part {self.name}: joint granularity needs joints")


@dataclass(frozen=True)
class Camera:
    name: str
    width: Optional[int] = None
    height: Optional[int] = None
    mount: str = ""


@dataclass(frozen=True)
class RobotSpec:
    name: str
    display_name: str
    control_hz: float
    joints: Tuple[Joint, ...]
    parts: Tuple[Part, ...]
    cameras: Tuple[Camera, ...] = ()
    max_action_rows: Optional[int] = None      # 一次动作块最多几行（None = 由环境决定）
    source: Dict[str, Any] = field(default_factory=dict)   # 生成来源：URDF 路径、sha256、提取脚本

    def __post_init__(self):
        names = [j.name for j in self.joints]
        if len(set(names)) != len(names):
            raise ValueError(f"{self.name}: duplicate joint names")
        known = set(names)
        pnames = [p.name for p in self.parts]
        if len(set(pnames)) != len(pnames):
            raise ValueError(f"{self.name}: duplicate part names")
        for p in self.parts:
            missing = [j for j in p.joints if j not in known]
            if missing:
                raise ValueError(f"{self.name}: part {p.name} references unknown joints {missing}")

    def joint(self, name: str) -> Joint:
        for j in self.joints:
            if j.name == name:
                return j
        raise KeyError(f"{self.name}: no joint {name!r}")

    def part(self, name: str) -> Part:
        for p in self.parts:
            if p.name == name:
                return p
        raise KeyError(f"{self.name}: no part {name!r} (parts: {[p.name for p in self.parts]})")

    def parts_of(self, kind: str) -> List[Part]:
        return [p for p in self.parts if p.kind == kind]

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "RobotSpec":
        return RobotSpec(
            name=d["name"], display_name=d.get("display_name", d["name"]), control_hz=float(d["control_hz"]),
            joints=tuple(Joint(**j) for j in d["joints"]),
            parts=tuple(Part(**{**p, "joints": tuple(p.get("joints", ())),
                                "granularity": tuple(p.get("granularity", ("joint",))),
                                "semantic_commands": tuple(p.get("semantic_commands", ()))}) for p in d["parts"]),
            cameras=tuple(Camera(**c) for c in d.get("cameras", ())),
            max_action_rows=d.get("max_action_rows"), source=dict(d.get("source", {})),
        )


# ---------------------------------------------------------------- 动作

@dataclass
class JointTargets:
    """关节级：一个部件的逐关节位置目标。positions 每行一个控制步，列顺序 = Part.joints。
    max_effort 可选，按关节给力 / 力矩上限（灵巧手抓软物体时用）。"""
    part: str
    positions: List[List[float]]
    max_effort: Optional[List[float]] = None
    kind: str = "joint_targets"


@dataclass
class EefPose:
    """语义级（手臂）：末端位姿行 [x, y, z, qx, qy, qz, qw]，默认 base_link 系、绝对位姿。"""
    part: str
    poses: List[List[float]]
    frame: str = "base_link"
    relative: bool = False
    kind: str = "eef_pose"


@dataclass
class HandCommand:
    """语义级（灵巧手）：手势 + 力度档位。"""
    part: str
    command: str
    force: str = "medium"
    kind: str = "hand_command"


@dataclass
class GripperCommand:
    """平行夹爪 / Dex1：closure 0 = 全开，1 = 全合。"""
    part: str
    closure: float
    force: str = "medium"
    kind: str = "gripper_command"


@dataclass
class BaseCommand:
    """底盘 / 腿：velocity = [vx, vy, wz]；delta = [dx, dy, dyaw_deg]；goal = [x, y, yaw_deg]（世界系）。"""
    part: str
    mode: str
    values: List[float]
    kind: str = "base_command"


@dataclass
class PostureCommand:
    """姿态预设（站立 / 下蹲 / 躯干升降），或按名字给的姿态量（height_delta_m、lean_deg）。"""
    part: str
    preset: Optional[str] = None
    values: Dict[str, float] = field(default_factory=dict)
    kind: str = "posture_command"


Command = Union[JointTargets, EefPose, HandCommand, GripperCommand, BaseCommand, PostureCommand]
_COMMAND_TYPES = {c.__dataclass_fields__["kind"].default: c
                  for c in (JointTargets, EefPose, HandCommand, GripperCommand, BaseCommand, PostureCommand)}


@dataclass
class Action:
    commands: List[Command]
    dt: Optional[float] = None                 # 行间隔（秒）；None = 1 / control_hz

    def to_dict(self) -> dict:
        return {"dt": self.dt, "commands": [asdict(c) for c in self.commands]}

    @staticmethod
    def from_dict(d: dict) -> "Action":
        cmds = []
        for c in d.get("commands", []):
            kind = c.get("kind")
            if kind not in _COMMAND_TYPES:
                raise ValueError(f"unknown command kind {kind!r}")
            cmds.append(_COMMAND_TYPES[kind](**c))
        return Action(commands=cmds, dt=d.get("dt"))


# ---------------------------------------------------------------- 观测

@dataclass
class Observation:
    """images 的值是帧的引用（文件路径或进程内对象 id），不在这里放像素数组。"""
    t: float
    joint_positions: Dict[str, float] = field(default_factory=dict)
    images: Dict[str, Any] = field(default_factory=dict)
    base_pose: Optional[List[float]] = None    # [x, y, yaw] 来自定位（真机里程计 / 仿真定位），不是物体真值
    extras: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------- 工具

RUNTIME_NAMES = ("step_policy", "hierarchical", "code_policy", "coding_agent", "controller", "vla_only")


def robot_matches(patterns: Sequence[str], robot: str) -> bool:
    """机器人匹配：'*' 任意，'g1_*' 通配，否则全名。"""
    return any(fnmatch.fnmatchcase(robot, p) for p in patterns)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, Any]                  # JSON schema（object）
    pack: str = ""                              # 工具包：g2 / g1_tasks / perception / vla …
    robots: Tuple[str, ...] = ("*",)            # 机器人名或通配（g1_*）
    runtimes: Tuple[str, ...] = RUNTIME_NAMES
    failures: Tuple[str, ...] = ()              # 可能的失败码
    source: str = ""
    moves_robot: bool = False                   # 会让真机动（含改变运动状态）
    needs_confirmation: bool = False            # 每次调用前必须有人确认；网关在未确认时拒绝
    invoke: str = ""                            # 实现入口（命令模板，相对 source 所在仓库）

    def applies_to(self, robot: str, runtime: str) -> bool:
        return robot_matches(self.robots, robot) and runtime in self.runtimes

    def to_mcp(self) -> dict:
        return {"name": self.name, "description": self.description, "inputSchema": self.parameters}


@dataclass
class ToolResult:
    status: str                                 # executed / failed
    reason: str = ""                            # 失败码（failures 之一）
    message: str = ""                           # 失败了什么；不给修改建议
    data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in ("executed", "failed"):
            raise ValueError(f"status must be executed/failed, got {self.status!r}")
        if self.status == "failed" and not self.reason:
            raise ValueError("a failed result needs a reason code")


@dataclass
class TraceEvent:
    wall: float
    kind: str                                   # tool_call / tool_result / model_call / episode / gate …
    payload: Dict[str, Any] = field(default_factory=dict)


def finite_rows(rows: Sequence[Sequence[float]]) -> bool:
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for r in rows for v in r)
