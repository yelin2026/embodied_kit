"""L1 / L2 本体：每种机器人的 RobotSpec（specs/*.json，由 URDF 生成）和动作安全检查。

新增机器人：在 profiles.py 写画像 → scripts/extract_robot_spec.py 生成 specs/<name>.json → 写本体适配器。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List

from ..core.registry import Registry
from ..core.schemas import Camera, Part, RobotSpec
from .profiles import PROFILES
from .urdf import read_joints, sha256

SPEC_DIR = Path(__file__).resolve().parent / "specs"
ROBOTS: Registry[RobotSpec] = Registry("robot")


def build_spec(name: str, urdf_path: str | Path, urdf_label: str = "") -> RobotSpec:
    """按画像从 URDF 生成 RobotSpec（只保留各部件用到的关节，顺序按部件、部件内按 URDF 顺序）。"""
    prof = PROFILES[name]
    all_joints = read_joints(urdf_path)
    parts: List[Part] = []
    used = []
    for p in prof["parts"]:
        names: tuple = ()
        if p.get("joint_regex"):
            rx = re.compile(p["joint_regex"])
            names = tuple(j.name for j in all_joints if rx.match(j.name))
            if not names:
                raise ValueError(f"{name}: part {p['name']} matched no joint in {urdf_path}")
            used += list(names)
        parts.append(Part(name=p["name"], kind=p["kind"], joints=names, granularity=tuple(p["granularity"]),
                          semantic_commands=tuple(p.get("semantic_commands", ())), notes=p.get("notes", "")))
    by_name = {j.name: j for j in all_joints}
    return RobotSpec(
        name=name, display_name=prof["display_name"], control_hz=prof["control_hz"],
        joints=tuple(by_name[n] for n in used), parts=tuple(parts),
        cameras=tuple(Camera(**c) for c in prof["cameras"]), max_action_rows=prof["max_action_rows"],
        source={"urdf": urdf_label or str(urdf_path), "urdf_sha256": sha256(urdf_path),
                "generator": "scripts/extract_robot_spec.py"},
    )


def load_spec(name: str) -> RobotSpec:
    if name not in ROBOTS:
        path = SPEC_DIR / f"{name}.json"
        if not path.exists():
            raise KeyError(f"no robot spec {name!r} ({path} missing; run scripts/extract_robot_spec.py)")
        ROBOTS.register(name, RobotSpec.from_dict(json.loads(path.read_text(encoding="utf-8"))))
    return ROBOTS.get(name)


def available() -> List[str]:
    return sorted(p.stem for p in SPEC_DIR.glob("*.json"))
