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
    assert {h.name for h in sims} == {"mm-dev4", "mm-dev4b", "mm-dev8"}
    for h in sims:
        assert h.ssh and h.sim_site and h.sim_root and h.kit_root
    assert man.python("light", man.host("ws")).startswith("/home/yelin/codes/venvs/")
    assert "/sim/venvs/bmkgen/" in man.python("bmkgen", man.host("mm-dev8"))
    for e in man.envs.values():
        if e.get("entry"):
            assert (ROOT / e["entry"]).exists(), e["entry"]


def test_remote_command_quotes_for_ssh(man):
    h = man.host("mm-dev4b")
    cmd = remote_command(h, ["bash", "tools/bmk.sh", "run", "2026-12-08 18:00", "open_mw$"], cwd="/a b",
                         env={"BMK_SITE": "mm-dev4", "MANIFEST": "configs/x y.json"})
    assert cmd[:5] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15"] and cmd[5] == "mm-dev4b"
    assert cmd[6] == ("cd '/a b' && BMK_SITE=mm-dev4 MANIFEST='configs/x y.json' "
                      "bash tools/bmk.sh run '2026-12-08 18:00' 'open_mw$'")
    assert remote_command(man.host("ws"), ["ls"]) == ["ls"]


def test_cli_dry_run_dispatch(capsys):
    assert cli.main(["--dry-run", "sim", "--host", "mm-dev4b", "--", "status"]) == 0
    out = capsys.readouterr().out
    assert "ssh" in out and "mm-dev4b" in out and "BMK_SITE=mm-dev4" in out and "maxinsights_sim_self" in out
    assert cli.main(["--dry-run", "bmk", "--", "status", "projects/x.yaml"]) == 0
    out = capsys.readouterr().out
    assert "create_bmk/.venv/bin/python" in out and "bmkgen.cli status projects/x.yaml" in out
    assert cli.main(["--dry-run", "g2", "test"]) == 0
    assert "pytest" in capsys.readouterr().out


def test_setup_inits_nested_submodules_before_sync(capsys, man):
    assert man.nested_submodules == {"maxinsights_sim_self": ["g2_agent", "unitree_g1_loco"]}
    r = Runner(dry_run=True)
    cli.sync_code(man, r, man.host("mm-dev4"))
    joined = [" ".join(c) for c in r.log]
    assert "submodule update --init -q g2_agent unitree_g1_loco" in joined[0]
    assert joined[-1].startswith("rsync -a --delete") and "mm-dev4:" in joined[-1]
    assert "--exclude=/maxinsights_sim_self/configs/bmkgen" in joined[-1]


def test_cli_sim_refuses_non_sim_host():
    assert cli.main(["--dry-run", "sim", "--host", "ws", "--", "status"]) == 2


class FakeRunner(Runner):
    """按命令内容回放 sim_self / create_bmk 的真实输出格式。"""

    def __init__(self, status_rounds=2, success=1, episodes=1):
        super().__init__()
        self.status_calls = 0
        self.status_rounds = status_rounds
        self.success, self.episodes = success, episodes

    def run(self, host, argv, cwd="", env=None, capture=True, timeout=None):
        cmd = remote_command(host, argv, cwd, env)
        self.log.append(cmd)
        s = " ".join(argv)
        if "install-bmk" in s:
            return Result(cmd, 0, "装好了：nine_art_mw_g2m，1 个任务 / 5 个 layout，参考解 5/5\n"
                                  "跑：MANIFEST=configs/bmkgen/nine_art_mw_g2m/manifest.json bash tools/bmk.sh run \"<截止时间>\"\n")
        if "bmk.sh run" in s:
            return Result(cmd, 0, "ref_20261208_101500_12345\n")
        if "bmk.sh status" in s:
            self.status_calls += 1
            done = self.episodes if self.status_calls >= self.status_rounds else 0
            return Result(cmd, 0, f"ref_20261208_101500_12345           回合 {self.episodes:2d}  跑完 {done:2d}  "
                                  f"成功 {self.success if done else 0:2d}  [batch] …\n")
        if argv[0] == "pgrep":
            return Result(cmd, 1 if self.status_calls >= self.status_rounds else 0)
        if "batch.log" in s:
            return Result(cmd, 0, "[batch] 报告已出 10:40：五层测评报告 /sim/report/r1/report/five_layer/index.html"
                                  "（单文件 /sim/report/r1/report/five_layer_standalone.html），仿真链路报告 x\n")
        return Result(cmd, 0)


def test_pipeline_end_to_end_with_fake_runner(man, tmp_path):
    r = FakeRunner(status_rounds=2, success=1, episodes=1)
    synced = []
    rec = bmk_eval.run(man, r, host="mm-dev4b", package="/pk/eval_package_nine_art_mw_g2m.tar.gz", filter="l0$",
                       wait=True, poll_s=0, sync_code=synced.append, out_dir=tmp_path)
    assert [h.name for h in synced] == ["mm-dev4b"]
    assert rec.manifest == "configs/bmkgen/nine_art_mw_g2m/manifest.json"
    assert rec.run_id == "ref_20261208_101500_12345"
    assert (rec.episodes, rec.finished, rec.success) == (1, 1, 1)
    assert rec.report == "/sim/report/r1/report/five_layer/index.html"
    assert rec.gate["verdict"] == "insufficient"          # 1 个回合远少于准入要求的 50
    joined = [" ".join(c) for c in r.log]
    assert any("rsync -a /pk/eval_package_nine_art_mw_g2m.tar.gz mm-dev4b:" in j for j in joined)
    run_cmd = next(j for j in joined if "bmk.sh run" in j)
    assert "POLICY=ref" in run_cmd and "REF_SERVER=auto" in run_cmd and "MANIFEST=configs/bmkgen/nine_art_mw_g2m" in run_cmd
    assert any("'[p]110_a2a_batch.sh ref_20261208_101500_12345'" in j for j in joined)
    saved = json.loads(next(tmp_path.glob("*_bmk_eval.json")).read_text())
    assert saved["run_id"] == rec.run_id and saved["gate"]["verdict"] == "insufficient"
    assert rec.steps[-1]["step"] == "record"


def test_pipeline_a2a_starts_gemini_proxy(man):
    r = FakeRunner()
    bmk_eval.run(man, r, host="mm-dev8", package="/pk/eval_package_x.tar.gz", policy="a2a",
                 a2a_config="g2crsb90d_gemini4argon_skill.json")
    joined = [" ".join(c) for c in r.log]
    assert any("bmk.sh proxy" in j for j in joined)
    run_cmd = next(j for j in joined if "bmk.sh run" in j)
    assert "POLICY=a2a" in run_cmd and "A2A_CONFIG=g2crsb90d_gemini4argon_skill.json" in run_cmd


def test_pipeline_rejects_bad_input(man):
    with pytest.raises(bmk_eval.PipelineError):
        bmk_eval.run(man, FakeRunner(), host="ws", package="/p.tar.gz")
    with pytest.raises(bmk_eval.PipelineError):
        bmk_eval.run(man, FakeRunner(), host="mm-dev4", package="/p.tar.gz", project="x.yaml")


def test_parse_status_picks_the_run():
    text = ("ref_1_1_1   回合  3  跑完  1  成功  0  x\n"
            "ref_2_2_2   回合 10  跑完 10  成功  7  y\n")
    assert bmk_eval.parse_status(text, "ref_2_2_2") == (10, 10, 7)
    assert bmk_eval.parse_status(text, "nope") is None


def test_submodules_track_main():
    gm = (ROOT / ".gitmodules")
    if not gm.exists():
        pytest.skip("not a git checkout")
    text = gm.read_text()
    assert text.count("branch = main") == text.count("[submodule ")
