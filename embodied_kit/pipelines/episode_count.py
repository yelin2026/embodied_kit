"""在仿真机器上统计一批回合：python -m embodied_kit.pipelines.episode_count <SIM_ROOT>/out/<run_id>

不依赖 sim_self 的 bmk.sh status（它只认 kosmo 任务的 g2*_manip_* 目录，不认 create_bmk 评测包的 bmkgen_* 回合）。
读批次自己的清单 episodes.txt（每行第一个字段是回合名）、每个回合的 end_epoch，以及判定结果
hook/*/result.json 里的 result.success / progress / end_reason。只用标准库，打印一行 JSON。
"""
from __future__ import annotations

import glob
import json
import os
import sys


def count(out_dir: str) -> dict:
    names = []
    try:
        with open(os.path.join(out_dir, "episodes.txt"), encoding="utf-8") as f:
            names = [ln.split()[0] for ln in f if ln.strip()]
    except OSError:
        pass
    eps = []
    for n in names:
        d = os.path.join(out_dir, n)
        row = {"episode": n, "finished": os.path.exists(os.path.join(d, "end_epoch")), "success": False}
        for p in sorted(glob.glob(os.path.join(d, "hook", "*", "result.json"))):
            try:
                r = json.load(open(p, encoding="utf-8")).get("result") or {}
            except (OSError, ValueError):
                continue
            row.update(success=bool(r.get("success")), progress=r.get("progress"), end_reason=r.get("end_reason"))
        eps.append(row)
    return {"episodes": len(eps), "finished": sum(e["finished"] for e in eps),
            "success": sum(e["success"] for e in eps), "per_episode": eps}


if __name__ == "__main__":
    print(json.dumps(count(sys.argv[1]), ensure_ascii=False))
