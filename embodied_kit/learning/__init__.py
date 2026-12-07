"""L5 学习闭环。v0 只有准入判据（gate.py）；探索 / 提炼 / 上架流程在 v3。"""
from .gate import Decision, GatePolicy, decide, wilson_interval  # noqa: F401
