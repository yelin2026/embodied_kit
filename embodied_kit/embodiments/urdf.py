"""从 URDF 读可动关节（名字、类型、限位、速度、力矩）。只用标准库。"""
from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List

from ..core.schemas import Joint

MOVABLE = ("revolute", "prismatic", "continuous")


def _f(v):
    return None if v is None else float(v)


def read_joints(path: str | Path) -> List[Joint]:
    root = ET.parse(str(path)).getroot()
    out = []
    for j in root.iter("joint"):
        jtype = j.get("type")
        if jtype not in MOVABLE:
            continue
        lim = j.find("limit")
        if jtype == "continuous" or lim is None:
            out.append(Joint(name=j.get("name"), type=jtype,
                             velocity=_f(lim.get("velocity")) if lim is not None else None,
                             effort=_f(lim.get("effort")) if lim is not None else None))
        else:
            out.append(Joint(name=j.get("name"), type=jtype, lower=_f(lim.get("lower")), upper=_f(lim.get("upper")),
                             velocity=_f(lim.get("velocity")), effort=_f(lim.get("effort"))))
    return out


def sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
