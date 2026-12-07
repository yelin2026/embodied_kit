"""工具网关：合约（只放行本会话的工具与参数）、去私有字段（真值、奖励、种子、主机路径）、预算、轨迹。

真值的运行时检查沿用评测插件（SKILL_EVAL_PLUGIN 的 truth_guard），见 g2 的 docs/INTERFACE.md；网关不读真值。
"""
from .budget import Budget, BudgetExhausted  # noqa: F401
from .contract import Contract, ContractError  # noqa: F401
from .sanitize import DEFAULT_PRIVATE_KEYS, sanitize  # noqa: F401
from .trace import TraceWriter, skill_log_stats  # noqa: F401
