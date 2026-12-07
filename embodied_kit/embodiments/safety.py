"""L2 本体适配层的统一动作检查：所有指令（尤其是灵巧手关节级）下发前都过这里。

mode="reject"：有违规就整条动作不下发，返回违规清单。
mode="clamp"：位置越限的值夹到限位内（记一条违规），其他违规（未知部件、维度错、非有限值、粒度不支持）仍拒绝。
速度只检查不夹：相邻两行的关节变化 / dt 超过 URDF 速度上限记违规（夹速度会改变轨迹形状，交给上层重新规划）。
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from typing import List, Tuple

from ..core.schemas import (BASE_MODES, FORCE_LEVELS, Action, BaseCommand, EefPose, GripperCommand, HandCommand,
                            JointTargets, PostureCommand, RobotSpec, finite_rows)


@dataclass
class Violation:
    part: str
    code: str          # unknown_part / granularity / shape / not_finite / position_limit / velocity_limit / value / too_many_rows
    message: str
    fatal: bool = True


def check_action(spec: RobotSpec, action: Action, mode: str = "reject",
                 velocity_margin: float = 1.0) -> Tuple[Action, List[Violation]]:
    if mode not in ("reject", "clamp"):
        raise ValueError("mode must be reject or clamp")
    out = copy.deepcopy(action)
    vs: List[Violation] = []
    dt = action.dt if action.dt else 1.0 / spec.control_hz
    for cmd in out.commands:
        try:
            part = spec.part(cmd.part)
        except KeyError as e:
            vs.append(Violation(cmd.part, "unknown_part", str(e)))
            continue
        if isinstance(cmd, JointTargets):
            if "joint" not in part.granularity:
                vs.append(Violation(part.name, "granularity", f"{part.name} does not accept joint-level commands"))
                continue
            n = len(part.joints)
            rows = cmd.positions
            if not rows or any(len(r) != n for r in rows):
                vs.append(Violation(part.name, "shape", f"each row needs {n} values ({', '.join(part.joints)})"))
                continue
            if not finite_rows(rows):
                vs.append(Violation(part.name, "not_finite", "positions must be finite numbers"))
                continue
            if spec.max_action_rows and len(rows) > spec.max_action_rows:
                vs.append(Violation(part.name, "too_many_rows", f"{len(rows)} rows > {spec.max_action_rows}"))
            if cmd.max_effort is not None:
                if len(cmd.max_effort) != n or not finite_rows([cmd.max_effort]):
                    vs.append(Violation(part.name, "shape", f"max_effort needs {n} finite values"))
                else:
                    for jn, e in zip(part.joints, cmd.max_effort):
                        lim = spec.joint(jn).effort
                        if e < 0 or (lim is not None and e > lim):
                            vs.append(Violation(part.name, "value", f"{jn}: max_effort {e} outside [0, {lim}]"))
            for i, jn in enumerate(part.joints):
                j = spec.joint(jn)
                for r in rows:
                    v = r[i]
                    lo = j.lower if j.lower is not None else -math.inf
                    hi = j.upper if j.upper is not None else math.inf
                    if v < lo or v > hi:
                        if mode == "clamp":
                            r[i] = min(max(v, lo), hi)
                            vs.append(Violation(part.name, "position_limit", f"{jn}: {v:.4f} clamped to [{lo}, {hi}]",
                                                fatal=False))
                        else:
                            vs.append(Violation(part.name, "position_limit", f"{jn}: {v:.4f} outside [{lo}, {hi}]"))
                if j.velocity:
                    for a, b in zip(rows, rows[1:]):
                        speed = abs(b[i] - a[i]) / dt
                        if speed > j.velocity * velocity_margin:
                            vs.append(Violation(part.name, "velocity_limit",
                                                f"{jn}: {speed:.3f}/s > limit {j.velocity}/s"))
                            break
        elif isinstance(cmd, EefPose):
            if "semantic" not in part.granularity or part.kind != "arm":
                vs.append(Violation(part.name, "granularity", f"{part.name} does not accept end-effector poses"))
                continue
            for r in cmd.poses:
                if len(r) != 7 or not finite_rows([r]):
                    vs.append(Violation(part.name, "shape", "pose rows are [x, y, z, qx, qy, qz, qw]"))
                    break
                if abs(math.sqrt(sum(q * q for q in r[3:])) - 1.0) > 1e-3:
                    vs.append(Violation(part.name, "value", "quaternion must be unit length"))
                    break
        elif isinstance(cmd, HandCommand):
            if part.kind != "hand" or cmd.command not in part.semantic_commands:
                vs.append(Violation(part.name, "granularity", f"{part.name} does not accept hand command {cmd.command!r}"))
            elif cmd.force not in FORCE_LEVELS:
                vs.append(Violation(part.name, "value", f"force must be one of {FORCE_LEVELS}"))
        elif isinstance(cmd, GripperCommand):
            if part.kind != "gripper":
                vs.append(Violation(part.name, "granularity", f"{part.name} is not a gripper"))
            elif not (isinstance(cmd.closure, (int, float)) and 0.0 <= cmd.closure <= 1.0):
                vs.append(Violation(part.name, "value", "closure must be within 0..1"))
            elif cmd.force not in FORCE_LEVELS:
                vs.append(Violation(part.name, "value", f"force must be one of {FORCE_LEVELS}"))
        elif isinstance(cmd, BaseCommand):
            if part.kind not in ("base", "legs") or cmd.mode not in BASE_MODES:
                vs.append(Violation(part.name, "granularity", f"{part.name} does not accept base mode {cmd.mode!r}"))
            elif len(cmd.values) != 3 or not finite_rows([cmd.values]):
                vs.append(Violation(part.name, "shape", "base values are 3 finite numbers"))
        elif isinstance(cmd, PostureCommand):
            if "semantic" not in part.granularity:
                vs.append(Violation(part.name, "granularity", f"{part.name} does not accept posture commands"))
        else:
            vs.append(Violation(getattr(cmd, "part", "?"), "shape", f"unknown command type {type(cmd).__name__}"))
    return out, vs


def fatal(vs: List[Violation]) -> List[Violation]:
    return [v for v in vs if v.fatal]
