"""环境清单、命令分发、ekit 命令行与 bmk-eval 流水线（用假的执行器，不碰任何机器）。"""
import json

import pytest

from conftest import ROOT
from embodied_kit import cli
from embodied_kit.envs import Manifest, Result, Runner, remote_command
from embodied_kit.pipelines import bmk_eval


@pytest.fixture
def man():
    return Manifest()


def test_manifest_hosts_and_envs(man):
    assert man.host(None).name == man.control_host == "ws" and man.host("ws").local
    sims = man.sim_hosts()
    assert {h.name for h in sims} == {"mm-dev4", "mm-dev8", "mm-dev8"}
    for h in sims:
        assert h.ssh and h.sim_site and h.sim_root and h.kit_root
    assert man.python("light", man.host("ws")).startswith("/home/yelin/codes/venvs/")
    assert "/sim/venvs/bmkgen/" in man.python("bmkgen", man.host("mm-dev8"))
    for e in man.envs.values():
        if e.get("entry"):
            assert (ROOT / e["entry"]).exists(), e["entry"]


def test_remote_command_quotes_for_ssh(man):
    h = man.host("mm-dev8")
    cmd = remote_command(h, ["bash", "tools/bmk.sh", "run", "2026-12-08 18:00", "open_mw$"], cwd="/a b",
                         env={"BMK_SITE": "mm-dev4", "MANIFEST": "configs/x y.json"})
    assert cmd[:5] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15"] and cmd[5] == "mm-dev8"
    assert cmd[6] == ("cd '/a b' && BMK_SITE=mm-dev4 MANIFEST='configs/x y.json' "
                      "bash tools/bmk.sh run '2026-12-08 18:00' 'open_mw$'")
    assert remote_command(man.host("ws"), ["ls"]) == ["ls"]


def test_cli_dry_run_dispatch(capsys):
    assert cli.main(["--dry-run", "sim", "--host", "mm-dev8", "--", "status"]) == 0
    out = capsys.readouterr().out
    assert "ssh" in out and "mm-dev8" in out and "BMK_SITE=mm-dev4" in out and "maxinsights_sim_self" in out
    assert cli.main(["--dry-run", "bmk", "--", "status", "projects/x.yaml"]) == 0
    out = capsys.readouterr().out
    assert "create_bmk/.venv/bin/python" in out and "bmkgen.cli status projects/x.yaml" in out
    assert cli.main(["--dry-run", "g2", "test"]) == 0
    assert "pytest" in capsys.readouterr().out


def test_setup_inits_nested_submodules_before_sync(capsys, man):
    assert man.nested_submodules == {"maxinsights_sim_self": ["g2_agent", "unitree_g1_loco"]}
    assert man.nested_overrides == {"maxinsights_sim_self/g2_agent": "g2_agent"}
    r = Runner(dry_run=True)
    cli.sync_code(man, r, man.host("mm-dev4"))
    joined = [" ".join(c) for c in r.log]
    assert "submodule update --init -q g2_agent unitree_g1_loco" in joined[0]
    assert "maxinsights_sim_self/g2_agent fetch -q /home/yelin/codes/embodied_kit/g2_agent HEAD" in joined[1]
    assert joined[-1].startswith("rsync -a --delete") and "mm-dev4:" in joined[-1]
    assert "--exclude=/maxinsights_sim_self/configs/bmkgen" in joined[-1]


@pytest.mark.parametrize("recipe,cfg", [("gemini4_hierarchical_g2", "g2crsb90d_gemini4argon_hier_skill.json"),
                                        ("g2_code_policy_gemini4", "g2crsb90d_gemini4argon_cap_skill.json")])
def test_pipeline_recipe_selects_runtime_config(capsys, recipe, cfg):
    assert cli.main(["--dry-run", "pipeline", "bmk-eval", "--host", "mm-dev8", "--package",
                     "/p/eval_package_x.tar.gz", "--recipe", recipe, "--no-sync"]) == 0
    out = capsys.readouterr().out
    assert f"A2A_CONFIG=../../g2_agent/configs/agent2act/{cfg}" in out and "TRACK=A" in out


def test_cli_sim_refuses_non_sim_host():
    assert cli.main(["--dry-run", "sim", "--host", "ws", "--", "status"]) == 2


class FakeRunner(Runner):
    """按命令内容回放 sim_self / create_bmk 的真实输出格式。"""

    RID = "a2a_20261208_101500_12345"

    def __init__(self, status_rounds=2, success=1, episodes=1, finished=None):
        super().__init__()
        self.status_calls = 0
        self.status_rounds = status_rounds
        self.success, self.episodes = success, episodes
        self.finished = episodes if finished is None else finished

    def run(self, host, argv, cwd="", env=None, capture=True, timeout=None):
        cmd = remote_command(host, argv, cwd, env)
        self.log.append(cmd)
        s = " ".join(argv)
        if "install-bmk" in s:
            return Result(cmd, 0, "装好了：nine_art_mw_g2m，1 个任务 / 5 个 layout，参考解 5/5\n"
                                  "跑：MANIFEST=configs/bmkgen/nine_art_mw_g2m/manifest.json bash tools/bmk.sh run \"<截止时间>\"\n")
        if "bmk.sh run" in s:
            return Result(cmd, 0, self.RID + "\n")
        if "episode_count" in s:
            self.status_calls += 1
            done = self.finished if self.status_calls >= self.status_rounds else 0
            c = {"episodes": self.episodes, "finished": done, "success": self.success if done else 0,
                 "per_episode": [{"episode": "bmkgen_x_l0", "finished": bool(done), "success": bool(self.success)}]}
            return Result(cmd, 0, json.dumps(c) + "\n")
        if argv[0] == "pgrep":
            return Result(cmd, 1 if self.status_calls >= self.status_rounds else 0)
        if "batch.log" in s:
            return Result(cmd, 0, "[batch] 报告已出 10:40：五层测评报告 /sim/report/r1/report/five_layer/index.html"
                                  "（单文件 /sim/report/r1/report/five_layer_standalone.html），仿真链路报告 x\n")
        return Result(cmd, 0)


def test_pipeline_end_to_end_with_fake_runner(man, tmp_path):
    r = FakeRunner(status_rounds=2, success=1, episodes=1)
    synced = []
    rec = bmk_eval.run(man, r, host="mm-dev8", package="/pk/eval_package_nine_art_mw_g2m.tar.gz", filter="l0$",
                       wait=True, poll_s=0, sync_code=synced.append, out_dir=tmp_path)
    assert [h.name for h in synced] == ["mm-dev8"]
    assert rec.manifest == "configs/bmkgen/nine_art_mw_g2m/manifest.json"
    assert rec.run_id == FakeRunner.RID
    assert (rec.episodes, rec.finished, rec.success, rec.abandoned) == (1, 1, 1, 0)
    assert rec.report == "/sim/report/r1/report/five_layer/index.html"
    assert rec.gate["verdict"] == "insufficient"          # 1 个回合远少于准入要求的 50
    joined = [" ".join(c) for c in r.log]
    assert any("rsync -a /pk/eval_package_nine_art_mw_g2m.tar.gz mm-dev8:" in j for j in joined)
    assert any("bmk.sh proxy" in j for j in joined)
    run_cmd = next(j for j in joined if "bmk.sh run" in j)
    for part in ("POLICY=a2a", "TRACK=A", "A2A_CONFIG=g2crsb90d_gemini4argon_skill.json",
                 "MANIFEST=configs/bmkgen/nine_art_mw_g2m"):
        assert part in run_cmd
    assert "REF_SERVER" not in run_cmd
    assert any(f"'[p]110_a2a_batch.sh {FakeRunner.RID}'" in j for j in joined)
    saved = json.loads(next(tmp_path.glob("*_bmk_eval.json")).read_text())
    assert saved["run_id"] == rec.run_id and saved["gate"]["verdict"] == "insufficient"
    assert rec.steps[-1]["step"] == "record"


def test_pipeline_track_b_uses_given_config_without_track_flag(man):
    r = FakeRunner()
    bmk_eval.run(man, r, host="mm-dev8", package="/pk/eval_package_x.tar.gz", track="B",
                 a2a_config="g2crsb90d_gemini4argon.json")
    run_cmd = next(" ".join(c) for c in r.log if "bmk.sh run" in " ".join(c))
    assert "A2A_CONFIG=g2crsb90d_gemini4argon.json" in run_cmd and "TRACK=" not in run_cmd


def test_pipeline_stops_waiting_when_batch_exits_with_abandoned_episodes(man):
    """12-08 实机：回合起不来被放弃时，跑完数永远小于回合数；批量脚本退出就该结束等待。"""
    r = FakeRunner(status_rounds=2, success=0, episodes=1, finished=0)
    rec = bmk_eval.run(man, r, host="mm-dev8", package="/pk/eval_package_x.tar.gz", wait=True, poll_s=0)
    assert (rec.episodes, rec.finished, rec.abandoned) == (1, 0, 1)
    assert rec.gate == {} and r.status_calls == 3          # 批次退出后再数一次


def test_pipeline_resume_only_waits(man):
    r = FakeRunner(status_rounds=1, success=1, episodes=1)
    rec = bmk_eval.run(man, r, host="mm-dev8", resume=FakeRunner.RID, wait=True, poll_s=0)
    joined = [" ".join(c) for c in r.log]
    assert not any("install-bmk" in j or "bmk.sh run" in j or "rsync" in j for j in joined)
    assert (rec.run_id, rec.finished, rec.success) == (FakeRunner.RID, 1, 1)


def test_runner_tolerates_bytes_cut_mid_character(man):
    """sim_self status 的 cut -c1-60 会把中文按字节切开；执行器不能因此崩。"""
    out = Runner().run(man.host("ws"), ["bash", "-c", "printf '\\xe5\\xae ok'"])
    assert out.ok and out.out.endswith(" ok")


def test_pipeline_rejects_bad_input(man):
    with pytest.raises(bmk_eval.PipelineError):
        bmk_eval.run(man, FakeRunner(), host="ws", package="/p.tar.gz")
    with pytest.raises(bmk_eval.PipelineError):
        bmk_eval.run(man, FakeRunner(), host="mm-dev4", package="/p.tar.gz", project="x.yaml")
    with pytest.raises(bmk_eval.PipelineError, match="reference"):
        bmk_eval.run(man, FakeRunner(), host="mm-dev4", package="/p.tar.gz", policy="ref")
    with pytest.raises(bmk_eval.PipelineError, match="skill config"):
        bmk_eval.run(man, FakeRunner(), host="mm-dev4", package="/p.tar.gz", track="A",
                     a2a_config="g2crsb90d_gemini4argon.json")


def test_episode_count_reads_batch_files(tmp_path):
    """目录结构照 12-08 实机批次 a2a_20261208_112007_2861（评测包回合名 bmkgen_*，sim_self status 不认）。"""
    from embodied_kit.pipelines.episode_count import count
    (tmp_path / "episodes.txt").write_text(
        "bmkgen_p_open__mw_l0 configs/bmkgen/p/cards/a.yaml 4 1\nbmkgen_p_open__mw_l1 configs/bmkgen/p/cards/a.yaml 4 1\n"
        "bmkgen_p_open__mw_l2 configs/bmkgen/p/cards/a.yaml 4 1\n")
    for name, success, done in (("l0", False, True), ("l1", True, True), ("l2", False, False)):
        d = tmp_path / f"bmkgen_p_open__mw_{name}"
        (d / "hook" / "x").mkdir(parents=True)
        if done:
            (d / "end_epoch").write_text("1")
            (d / "hook" / "x" / "result.json").write_text(json.dumps(
                {"frames": 1, "result": {"success": success, "progress": 1.0 if success else 0.5,
                                         "end_reason": "goal" if success else "false_claim"}}))
    c = count(str(tmp_path))
    assert (c["episodes"], c["finished"], c["success"]) == (3, 2, 1)
    assert c["per_episode"][0]["end_reason"] == "false_claim" and c["per_episode"][0]["progress"] == 0.5
    assert count(str(tmp_path / "missing"))["episodes"] == 0


def test_every_submodule_tracks_a_branch():
    gm = (ROOT / ".gitmodules")
    if not gm.exists():
        pytest.skip("not a git checkout")
    text = gm.read_text()
    assert text.count("branch = ") == text.count("[submodule ")
    assert "branch = humanoid-arena/container" in text and "branch = humanoid-dex1-gripper" in text


def test_runner_turns_timeouts_into_failures(man):
    """12-09：mm-dev4b 释放后 ssh 卡住，ekit hosts 直接崩；超时应当是一条失败结果。"""
    r = Runner().run(man.host("ws"), ["sleep", "5"], timeout=0.2)
    assert r.code == 124 and "timed out" in r.err


def test_pipeline_keeps_waiting_when_ssh_fails(man):
    """12-09 实跑：pgrep 经 ssh 失败（255，连接复用被拒）被当成批次已退出，提前停等、漏记成功。"""

    class Flaky(FakeRunner):
        def __init__(self):
            super().__init__(status_rounds=3, success=1, episodes=1)
            self.pgrep_calls = 0

        def run(self, host, argv, cwd="", env=None, capture=True, timeout=None):
            if argv[0] == "pgrep":
                self.pgrep_calls += 1
                if self.pgrep_calls == 1:
                    return Result(remote_command(host, argv), 255, "", "mux_client_request_session: refused")
            return super().run(host, argv, cwd, env, capture, timeout)

    r = Flaky()
    rec = bmk_eval.run(man, r, host="mm-dev4", resume=FakeRunner.RID, wait=True, poll_s=0)
    assert (rec.finished, rec.success) == (1, 1) and r.pgrep_calls >= 2
