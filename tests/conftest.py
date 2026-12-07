import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from embodied_kit.upstream import ensure_g2_on_path  # noqa: E402

G2 = ensure_g2_on_path()          # g2_agent 子模块（或 EKIT_G2_AGENT 指向的检出）

# 外部仓库位置（契约测试、URDF 复核用）；不存在则相关测试跳过
CODES = Path(os.environ.get("EKIT_CODES_ROOT", "/home/yelin/codes"))
SIM_SELF = Path(os.environ.get("EKIT_SIM_SELF", str(CODES / "maxinsights_sim_self")))
