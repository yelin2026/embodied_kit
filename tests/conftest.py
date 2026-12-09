import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from embodied_kit.upstream import ensure_g2_on_path  # noqa: E402

G2 = ensure_g2_on_path()          # g2_agent 子模块（或 EKIT_G2_AGENT 指向的检出）

# 外部仓库位置（URDF 复核用）；不存在则相关测试跳过
CODES = Path(os.environ.get("EKIT_CODES_ROOT", "/home/yelin/codes"))


def _submodule_or(name: str, fallback: Path) -> Path:
    """优先用本仓库里已初始化的子模块，否则用 fallback（工作站上的独立检出）。"""
    sub = ROOT / name
    return sub if sub.is_dir() and any(sub.iterdir()) else fallback


SIM_SELF = Path(os.environ.get("EKIT_SIM_SELF", "") or _submodule_or("maxinsights_sim_self", CODES / "maxinsights_sim_self"))
CREATE_BMK = Path(os.environ.get("EKIT_CREATE_BMK", "") or _submodule_or("create_bmk", CODES / "create_bmk"))
SUBMODULES = {
    "g2_agent": "yelin2026/g2_agent",
    "maxinsights_sim_self": "yelin2026/evaluate_sim_bmk",
    "create_bmk": "yelin2026/generative-sim-bmk",
    "unitree_g1_loco": "yelin2026/unitree_g1_loco",
    "robot_team_skill": "max-insights/robot-team-skill",
    "third_party/rax": "yelin2026/rax",
    "third_party/rax-humanoid-arena": "yelin2026/rax",
    "third_party/rax-humanoid-arena-dex1": "yelin2026/rax",
}
