"""step_policy 运行方式：Agent2Act + g2 原子技能（A 轨）。代码在 g2_agent 子模块里。

评测时由 maxinsights_sim_self 的 tools/kosmo/p110_a2a_episode.sh 启动（TRACK=A，直接用 sim_self 自己的
g2_agent 子模块）。这里给出同一条启动命令，供本地单独起服务、写测试和新运行方式对照；
命令与环境变量必须和 episode 脚本一致：tests/test_contract.py 检查。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from ..upstream import g2_root

USAGE_WRAPPER = "tools/tracks/a2a_usage_serve.py"
SKILL_SERVE = "tools/skills/a2a_skill_serve.py"
NAV_SCENES = {"kosmo_teahouse", "sandbox_store"}


@dataclass
class Launch:
    argv: List[str]
    env: Dict[str, str]
    cwd: str
    work_dir: str
    notes: List[str] = field(default_factory=list)


def nav_scene_for(task: str) -> str:
    """同 episode 脚本：超市 BMK 用 genie sandbox store，其余用 kosmo 茶水间。"""
    return "sandbox_store" if ("mk_store" in task or "sandbox_store" in task) else "kosmo_teahouse"


def build_launch(agent2act_config: str, work_dir: str, port: int, agent2act_dir: str, *, task: str = "",
                 python: str = "/usr/bin/python3.12", max_calls: int = 20, g2: Optional[Path] = None,
                 eval_plugin: str = "", extra_env: Optional[Dict[str, str]] = None) -> Launch:
    """agent2act_config：相对 g2_agent 根目录的路径（configs/agent2act/…）或绝对路径。"""
    code = Path(g2 or g2_root())
    w = Path(work_dir)
    cfg = Path(agent2act_config)
    if not cfg.is_absolute():
        cfg = code / cfg
    scene = nav_scene_for(task)
    env = {
        "PYTHONPATH": "src",
        "LLM_USAGE_LOG": str(w / "llm_usage.jsonl"),
        "SKILL_LOG": str(w / "skill_log.jsonl"),
        "SKILL_TASK": task,
        "SKILL_HOOK_DIR": str(w / "hook"),
        "SKILL_MAX_CALLS": str(max_calls),
        "BMK_TARGET_FILE": str(w / "targets.json"),
        "NAV_MAP": str(code / "configs/nav/maps" / scene),
        "NAV_PLACES": str(code / "configs/nav/places" / f"{scene}.json"),
        "NAV_LOG": str(w / "nav_log.jsonl"),
        "NAV_TUCK": "1",
        "NAV_PARAMS": '{"allow_squeeze": true, "pace_s": 0.8}',
        "NAV_FAST_FILE": str(w / "nav_active"),
        "POLICY_DONE_FILE": str(w / "policy_done"),
    }
    notes = []
    if eval_plugin:
        env["SKILL_EVAL_PLUGIN"] = eval_plugin
    else:
        notes.append("no SKILL_EVAL_PLUGIN: no truth_guard and no SKILL_GT / reference solutions")
    if "_skill_ref_" in cfg.name:
        env["SKILL_ALLOW_GT_ARGS"] = "1"
    env.update(extra_env or {})
    argv = [python, str(code / USAGE_WRAPPER), str(code / SKILL_SERVE), "--config", str(cfg), "--port", str(port),
            "--log-file", str(w / "agent2act.jsonl"), "--trace-dir", str(w / "agent2act.trace")]
    return Launch(argv=argv, env=env, cwd=str(agent2act_dir), work_dir=str(w), notes=notes)
