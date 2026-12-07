"""回复给 agent 之前去掉私有字段：仿真原生奖励与分数、中间成功、种子、布局 ID、物体真值，以及主机路径。

键名按"等于"匹配（大小写不敏感），递归处理 dict / list。主机路径按前缀替换成 <hidden>。
"""
from __future__ import annotations

from typing import Any, Iterable

DEFAULT_PRIVATE_KEYS = frozenset({
    "reward", "rewards", "native_reward", "score", "native_score", "partial_score", "intermediate_success",
    "seed", "seeds", "layout_id", "layout_ids", "instance_id", "episode_seed",
    "object_poses", "object_states", "targets", "truth", "ground_truth", "gt_pose",
})


def sanitize(value: Any, private_keys: Iterable[str] = DEFAULT_PRIVATE_KEYS,
             hidden_prefixes: Iterable[str] = ()) -> Any:
    keys = {k.lower() for k in private_keys}
    prefixes = tuple(p for p in hidden_prefixes if p)

    def walk(v):
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items() if not (isinstance(k, str) and k.lower() in keys)}
        if isinstance(v, (list, tuple)):
            return type(v)(walk(x) for x in v)
        if isinstance(v, str) and prefixes and v.startswith(prefixes):
            return "<hidden>"
        return v

    return walk(value)
