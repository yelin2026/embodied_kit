"""上游仓库的位置。g2_agent 以 git 子模块挂在仓库的 g2_agent/ 目录（固定提交号），开发包只引用、不复制。

EKIT_G2_AGENT 可指向另一个 g2_agent 检出（例如 maxinsights_sim_self 里的子模块），便于对照测试。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def g2_root() -> Path:
    return Path(os.environ.get("EKIT_G2_AGENT", str(REPO / "g2_agent"))).resolve()


def ensure_g2_on_path() -> Path:
    """把 g2_agent 根目录放进 sys.path，使 `import skills` / `import navigation` 指向子模块里的代码。"""
    root = g2_root()
    if not (root / "skills" / "atoms.py").is_file():
        raise FileNotFoundError(f"g2_agent not found at {root}: run `git submodule update --init` or set EKIT_G2_AGENT")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root
