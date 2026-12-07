"""从 URDF 生成 embodied_kit/embodiments/specs/<robot>.json。

  python scripts/extract_robot_spec.py --robot g2_crsb_90d --urdf <URDF 路径> [--label <写进 source 的相对路径>]
  python scripts/extract_robot_spec.py --all --codes-root /home/yelin/codes     # 按画像里的 default_urdf 全部重新生成
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from embodied_kit.embodiments import SPEC_DIR, build_spec  # noqa: E402
from embodied_kit.embodiments.profiles import PROFILES  # noqa: E402


def write(name: str, urdf: Path, label: str) -> Path:
    spec = build_spec(name, urdf, label)
    SPEC_DIR.mkdir(parents=True, exist_ok=True)
    out = SPEC_DIR / f"{name}.json"
    out.write_text(json.dumps(spec.to_dict(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts = {p.name: len(p.joints) for p in spec.parts}
    print(f"{out}: {len(spec.joints)} joints {counts}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--robot", choices=sorted(PROFILES))
    ap.add_argument("--urdf")
    ap.add_argument("--label", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--codes-root", default="/home/yelin/codes")
    a = ap.parse_args()
    if a.all:
        for name, prof in PROFILES.items():
            write(name, Path(a.codes_root) / prof["default_urdf"], prof["default_urdf"])
    elif a.robot and a.urdf:
        write(a.robot, Path(a.urdf), a.label or a.urdf)
    else:
        ap.error("give --robot and --urdf, or --all")


if __name__ == "__main__":
    main()
