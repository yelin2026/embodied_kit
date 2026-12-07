"""调用预算（对应 g2 的 SKILL_MAX_CALLS、rax 的 episode 预算）。用完后新的调用被拒，不打断正在执行的动作。"""
from __future__ import annotations

from dataclasses import dataclass


class BudgetExhausted(Exception):
    pass


@dataclass
class Budget:
    limit: int = 0            # 0 = 不限
    used: int = 0

    @property
    def left(self) -> float:
        return float("inf") if not self.limit else max(0, self.limit - self.used)

    def charge(self, n: int = 1) -> int:
        if self.limit and self.used + n > self.limit:
            raise BudgetExhausted(f"budget of {self.limit} calls used up")
        self.used += n
        return self.used
