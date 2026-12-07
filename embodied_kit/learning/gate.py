"""准入测试判据（设计文档第 9 节）。新能力（VLA 工具、代码技能、升级后的原子技能）上架前都按这里判。

样本量：仿真每个子任务类别 N = 50（判定不清追加到 100），真机 N = 20 只做确认。
有基线：候选成功率 ≥ 基线 + 10 个百分点，且候选的 Wilson 95% 下界 ≥ 基线成功率 → 上架；
        差距在 0–10 个百分点（或差距够但下界不够）且 N < 100 → 追加到 100 再判；其余 → 不上架。
无基线：成功率 ≥ 80% 且 Wilson 下界 ≥ 65% → 上架；否则 N < 100 且成功率 ≥ 80% → 追加；其余 → 不上架。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Tuple


def wilson_interval(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must be within 0..n")
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


@dataclass(frozen=True)
class GatePolicy:
    n_sim: int = 50
    n_sim_extended: int = 100
    n_real: int = 20
    margin: float = 0.10
    abs_min_rate: float = 0.80
    abs_min_lower: float = 0.65
    z: float = 1.96


@dataclass(frozen=True)
class Decision:
    verdict: str            # promote / extend / reject / insufficient
    reason: str
    rate: float
    lower: float
    upper: float
    n: int
    baseline: Optional[float]


def decide(k: int, n: int, baseline: Optional[float] = None, policy: GatePolicy = GatePolicy(),
           real_robot: bool = False) -> Decision:
    """k / n = 候选在同条件 A/B 下的成功次数 / 回合数；baseline = 基线在同一批布局上的成功率（无基线给 None）。"""
    need = policy.n_real if real_robot else policy.n_sim
    lo, hi = wilson_interval(k, n, policy.z)
    rate = k / n
    if n < need:
        return Decision("insufficient", f"need at least {need} episodes, have {n}", rate, lo, hi, n, baseline)
    can_extend = (not real_robot) and n < policy.n_sim_extended
    if baseline is None:
        if rate >= policy.abs_min_rate and lo >= policy.abs_min_lower:
            return Decision("promote", f"rate {rate:.2f} >= {policy.abs_min_rate} and lower {lo:.2f} >= "
                                       f"{policy.abs_min_lower}", rate, lo, hi, n, None)
        if can_extend and rate >= policy.abs_min_rate:
            return Decision("extend", f"rate ok but lower {lo:.2f} < {policy.abs_min_lower}: run to "
                                      f"{policy.n_sim_extended}", rate, lo, hi, n, None)
        return Decision("reject", f"rate {rate:.2f} / lower {lo:.2f} below the bar for a new capability",
                        rate, lo, hi, n, None)
    if not 0.0 <= baseline <= 1.0:
        raise ValueError("baseline must be a rate within 0..1")
    diff = rate - baseline
    if diff >= policy.margin and lo >= baseline:
        return Decision("promote", f"+{diff * 100:.0f} pp over baseline and lower {lo:.2f} >= {baseline:.2f}",
                        rate, lo, hi, n, baseline)
    if can_extend and diff >= 0:
        return Decision("extend", f"+{diff * 100:.0f} pp, not conclusive: run to {policy.n_sim_extended}",
                        rate, lo, hi, n, baseline)
    return Decision("reject", f"{diff * 100:+.0f} pp vs baseline (lower {lo:.2f})", rate, lo, hi, n, baseline)
