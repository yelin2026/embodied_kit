"""与 maxinsights_sim_self / create_bmk 的调用契约（设计文档第 10 节）。

sim_self 直接以子模块使用 g2_agent；本仓库也以子模块引用同一个 g2_agent。这里检查开发包对 g2_agent 的
假设（入口、参数、环境变量、文件约定、日志事件）仍成立，以及 build_launch 与 episode 脚本一致。
"""
import re

import pytest

from conftest import CREATE_BMK, G2, ROOT, SIM_SELF, SUBMODULES
from embodied_kit.runtimes.step_policy import SKILL_SERVE, USAGE_WRAPPER, build_launch

# 由评测插件（SKILL_EVAL_PLUGIN，即 sim_self 的 skill_eval/）读取、g2_agent 只透传的变量
PLUGIN_ONLY_ENV = {"SKILL_GT_NOISE"}
ENTRYPOINTS = ("tools/skills/a2a_skill_serve.py", "tools/nav/a2a_nav_serve.py", "tools/tracks/a2a_usage_serve.py")
CODE_DIRS = ("skills", "navigation", "tools")


def _code_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="ignore")
                     for d in CODE_DIRS for p in (G2 / d).rglob("*.py"))


def test_submodules_declared():
    gm = ROOT / ".gitmodules"
    if not gm.exists():
        pytest.skip("not a git checkout")
    text = gm.read_text()
    for path, repo in SUBMODULES.items():
        assert f"path = {path}" in text, path
        assert f"{repo}.git" in text, repo


def test_create_bmk_reaches_agent_through_sim_self():
    """create_bmk 不直接引用 g2_agent，而是经 evaluate_sim_bmk（= sim_self）子模块的 bmk.sh 调用。"""
    gm = CREATE_BMK / ".gitmodules"
    if not gm.exists():
        pytest.skip(f"{CREATE_BMK} not checked out")
    assert "evaluate_sim_bmk" in gm.read_text()


def test_entrypoints_exist():
    for e in ENTRYPOINTS:
        assert (G2 / e).is_file(), e


def test_skill_serve_reads_config_flag():
    src = (G2 / SKILL_SERVE).read_text(encoding="utf-8")
    assert '"--config"' in src and '"--config="' in src


def test_interface_env_vars_are_used_by_code():
    doc = (G2 / "docs/INTERFACE.md").read_text(encoding="utf-8")
    section = doc.split("## 2.", 1)[1].split("## 3.", 1)[0]
    names = set(re.findall(r"`([A-Z][A-Z0-9_]+)`", section))
    code = _code_text()
    missing = sorted(n for n in names - PLUGIN_ONLY_ENV if n not in code)
    assert names and missing == []


def test_file_conventions_are_used_by_code():
    code = _code_text()
    for n in ("POLICY_DONE_FILE", "NAV_FAST_FILE", "BMK_TARGET_FILE", "NAV_ACTORS_FILE"):
        assert n in code, n


def test_skill_log_events_kept():
    src = (G2 / SKILL_SERVE).read_text(encoding="utf-8")
    for ev in ("issued", "finished", "sequence_finished"):
        assert f'event="{ev}"' in src, ev


def test_reference_config_naming():
    assert list((G2 / "configs/agent2act").glob("*_skill_ref_*.json")), \
        "reference-solution configs (*_skill_ref_*) are part of the contract"


def test_launch_matches_episode_script():
    script = SIM_SELF / "tools/kosmo/p110_a2a_episode.sh"
    if not script.exists():
        pytest.skip(f"{script} not on this machine")
    sh = script.read_text(encoding="utf-8")
    for e in (USAGE_WRAPPER, SKILL_SERVE):
        assert e in sh, f"episode script no longer launches {e}"
    for flag in ("--config", "--port", "--log-file", "--trace-dir"):
        assert flag in sh
    launch = build_launch("configs/agent2act/g2crsb90d_gemini4argon_skill.json", "/tmp/w", 18700, "/workspace/a2a",
                          task="kosmo_k01")
    for k in launch.env:
        if k.startswith(("SKILL_", "NAV_", "POLICY_", "BMK_TARGET")):
            assert k in sh, f"{k} set by build_launch but not by the episode script"
    assert launch.argv[1] == str(G2 / USAGE_WRAPPER) and launch.argv[2] == str(G2 / SKILL_SERVE)


def test_ref_config_enables_gt_args():
    ref = sorted((G2 / "configs/agent2act").glob("*_skill_ref_*.json"))[0]
    assert build_launch(str(ref), "/tmp/w", 1, "/a").env.get("SKILL_ALLOW_GT_ARGS") == "1"
    assert "SKILL_ALLOW_GT_ARGS" not in build_launch("configs/agent2act/g2crsb90d_opus55_skill.json", "/tmp/w", 1,
                                                     "/a").env
