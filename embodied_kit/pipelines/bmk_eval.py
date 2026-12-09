"""组合流水线 bmk-eval：create_bmk 评测包 → sim_self 评测 → 准入判定 → 记录。

  1. 评测包：--package 给现成的 .tar.gz；或 --project 让 create_bmk（bmkgen 环境，工作站）现场 export
  2. 同步代码到仿真机器（开发包检出，含子模块）并把评测包放进它的 inbox
  3. sim_self install-bmk 装包，bmk.sh run 起一批（POLICY=a2a，TRACK=A 技能轨 / B 原子控制轨），打印 run id。
     评测包没有 sim_self 侧的参考解（参考解在 create_bmk 的 accept / s8 里跑过，结果在包的 manifest 里），
     所以这里不接受 POLICY=ref（sim_self 会重试 3 次后放弃，白占 GPU）
  4. --wait：每分钟看 bmk.sh status；批量脚本退出就算结束（它会自动出五层报告），放弃的回合单独记
  5. 按成功数 / 回合数调 learning.gate.decide（可给 --baseline），结果写 runs/pipelines/<时间>_bmk_eval.json

模块之间只靠文件与命令行衔接：评测包、manifest 路径、run id、status 行。不 import 另一个模块的代码。
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shlex
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional

from ..envs import Host, Manifest, Runner
from ..learning import decide

MANIFEST_LINE = re.compile(r"MANIFEST=(\S+manifest\.json)")
PACKAGE_LINE = re.compile(r"(\S*eval_package_\S+\.tar\.gz)")
RUN_ID = re.compile(r"^((?:ref|a2a|smoke|diag|ekit)\w*_\d{8}_\d{6}_\d+)\s*$", re.M)
REPORT_LINE = re.compile(r"(\S+five_layer\S*\.html)")


class PipelineError(RuntimeError):
    pass


@dataclass
class Record:
    pipeline: str = "bmk-eval"
    started: str = ""
    host: str = ""
    package: str = ""
    remote_package: str = ""
    manifest: str = ""
    policy: str = ""
    track: str = ""
    abandoned: int = 0
    filter: str = "."
    run_id: str = ""
    episodes: int = 0
    finished: int = 0
    success: int = 0
    report: str = ""
    per_episode: List[dict] = field(default_factory=list)
    gate: dict = field(default_factory=dict)
    steps: List[dict] = field(default_factory=list)


def _step(rec: Record, name: str, **kw):
    rec.steps.append({"step": name, "wall": round(time.time(), 1), **kw})


def sim_env(host: Host, extra: Optional[dict] = None) -> dict:
    return {"BMK_SITE": host.sim_site, **(extra or {})}


def sim_dir(host: Host) -> str:
    return f"{host.kit_root}/maxinsights_sim_self"


def export_package(man: Manifest, runner: Runner, project: str) -> str:
    ws = man.host(man.control_host)
    py = man.python("bmkgen", ws)
    r = runner.run(ws, [py, "-m", "bmkgen.cli", "export", project], cwd=f"{ws.kit_root}/create_bmk")
    if not r.ok:
        raise PipelineError(f"create_bmk export failed:\n{r.err[-2000:]}")
    m = PACKAGE_LINE.findall(r.out + r.err)
    if not m and not runner.dry_run:
        raise PipelineError("create_bmk export did not print an eval_package_*.tar.gz path")
    return m[-1] if m else "<package>"


TRACKS = ("A", "B")


def run(man: Manifest, runner: Runner, *, host: str, package: str = "", project: str = "", policy: str = "a2a",
        track: str = "A", a2a_config: str = "", filter: str = ".", deadline_h: float = 6.0, max_parallel: int = 0,
        followup: str = "auto", gpus: str = "",
        baseline: Optional[float] = None, wait: bool = False, poll_s: float = 60.0, sync_code=None,
        out_dir: Optional[Path] = None, timeout_h: float = 12.0, resume: str = "") -> Record:
    """resume=<run_id>：批次已经起了（例如等待进程中断），只做等待、判定与记录。"""
    h = man.host(host)
    if "sim" not in h.roles:
        raise PipelineError(f"{host} is not a sim host (sim hosts: {[x.name for x in man.sim_hosts()]})")
    if resume:
        rec = Record(started=dt.datetime.now().isoformat(timespec="seconds"), host=host, policy=policy, track=track,
                     filter=filter, run_id=resume)
        _step(rec, "resume", run_id=resume)
        return _wait_and_judge(man, runner, h, rec, baseline, wait, poll_s, out_dir, timeout_h)
    if bool(package) == bool(project):
        raise PipelineError("give exactly one of --package or --project")
    if policy != "a2a":
        raise PipelineError("eval packages have no sim_self reference policy (their reference solutions run in "
                            "create_bmk accept / s8 and are recorded in the package manifest); use --policy a2a")
    if track not in TRACKS:
        raise PipelineError(f"track must be one of {TRACKS}")
    if track == "A" and a2a_config and "_skill" not in a2a_config:
        raise PipelineError(f"track A needs a skill config (*_skill*.json), got {a2a_config}")
    rec = Record(started=dt.datetime.now().isoformat(timespec="seconds"), host=host, policy=policy, track=track,
                 filter=filter)
    ws = man.host(man.control_host)

    # 1. 评测包
    if project:
        package = export_package(man, runner, project)
        _step(rec, "export", project=project, package=package)
    rec.package = package

    # 2. 代码与评测包到仿真机器
    if sync_code:
        sync_code(h)
        _step(rec, "sync_code", kit_root=h.kit_root)
    inbox = f"{h.sim_root}/ekit_inbox"
    rec.remote_package = f"{inbox}/{Path(package).name}"
    if not h.local:
        runner.run(h, ["mkdir", "-p", inbox])
        r = runner.run(ws, ["rsync", "-a", package, f"{h.ssh}:{rec.remote_package}"])
        if not r.ok:
            raise PipelineError(f"copy package to {host} failed: {r.err[-500:]}")
    else:
        rec.remote_package = package
    _step(rec, "package_on_host", path=rec.remote_package)

    # 3. 装包、起批
    r = runner.run(h, ["bash", "tools/bmk.sh", "install-bmk", rec.remote_package], cwd=sim_dir(h), env=sim_env(h))
    if not r.ok:
        raise PipelineError(f"install-bmk failed on {host}:\n{(r.out + r.err)[-2000:]}")
    m = MANIFEST_LINE.search(r.out + r.err)
    if not m and not runner.dry_run:
        raise PipelineError("install-bmk did not print the MANIFEST path")
    rec.manifest = m.group(1) if m else "configs/bmkgen/<project>/manifest.json"
    _step(rec, "install", manifest=rec.manifest)

    env = {"MANIFEST": rec.manifest, "POLICY": policy}
    r = runner.run(h, ["bash", "tools/bmk.sh", "proxy"], cwd=sim_dir(h), env=sim_env(h))
    _step(rec, "gemini_proxy", ok=r.ok)
    if track == "A":
        env["TRACK"] = "A"
        env["A2A_CONFIG"] = a2a_config or "g2crsb90d_gemini4argon_skill.json"
    elif a2a_config:
        env["A2A_CONFIG"] = a2a_config
    if max_parallel:
        env["MAX_PARALLEL"] = str(max_parallel)
    if followup != "auto":                       # sim_self 缺省：A 轨批次结束后自动起诊断跟进（隔离 + D2 / D3，另占 GPU）
        env["DIAG_FOLLOWUP"] = followup
    if gpus:                                     # 只用这些卡（站点配置的 GPUS）：别的会话占着其他卡时
        env["GPUS"] = gpus
    deadline = (dt.datetime.now() + dt.timedelta(hours=deadline_h)).strftime("%Y-%m-%d %H:%M")
    r = runner.run(h, ["bash", "tools/bmk.sh", "run", deadline, filter], cwd=sim_dir(h), env=sim_env(h, env))
    if not r.ok:
        raise PipelineError(f"bmk.sh run failed on {host}:\n{(r.out + r.err)[-2000:]}")
    ids = RUN_ID.findall(r.out)
    if not ids and not runner.dry_run:
        raise PipelineError(f"bmk.sh run printed no run id:\n{r.out[-1000:]}")
    rec.run_id = ids[-1] if ids else "<run_id>"
    _step(rec, "run", run_id=rec.run_id, deadline=deadline)
    return _wait_and_judge(man, runner, h, rec, baseline, wait, poll_s, out_dir, timeout_h)


def _wait_and_judge(man: Manifest, runner: Runner, h: Host, rec: Record, baseline, wait, poll_s, out_dir,
                    timeout_h) -> Record:
    # 4. 等待
    if wait and not runner.dry_run:
        t_end = time.time() + timeout_h * 3600
        py = man.python("light", h)

        def count() -> bool:
            # 自己数（bmk.sh status 不认评测包的 bmkgen_* 回合目录）
            r = runner.run(h, [py, "-m", "embodied_kit.pipelines.episode_count", f"{h.sim_root}/out/{rec.run_id}"],
                           cwd=h.kit_root)
            try:
                c = json.loads(r.out.strip().splitlines()[-1]) if r.ok and r.out.strip() else None
            except ValueError:
                c = None
            if c is None:
                return False
            rec.episodes, rec.finished, rec.success = c["episodes"], c["finished"], c["success"]
            rec.per_episode = c["per_episode"]
            return True

        while True:
            count()
            # [p] 让模式不匹配 ssh 远端 shell 自己的命令行（否则 pgrep 永远找到它）。
            # 只有 pgrep 明确"没有这个进程"（退出码 1）才算结束；ssh 失败（255，如连接复用被拒）不算（12-09 实跑）
            alive = runner.run(h, ["pgrep", "-f", f"[p]110_a2a_batch.sh {rec.run_id}"]).code
            if alive == 1:                      # 批量脚本退出 = 这批结束（含放弃的回合），报告已在它退出前出完
                for _ in range(5):              # 退出之后再数一次：拿到最后一个回合的 end_epoch 与判定
                    if count():
                        break
                    time.sleep(min(poll_s, 10))
                break
            if time.time() > t_end:
                _step(rec, "wait_timeout", episodes=rec.episodes, finished=rec.finished)
                break
            time.sleep(poll_s)
        log = runner.run(h, ["bash", "-c", f"tail -50 {shlex.quote(h.sim_root)}/out/{rec.run_id}/batch.log"])
        rep = REPORT_LINE.findall(log.out)
        rec.report = rep[0] if rep else ""          # 批量脚本最后一行：五层测评报告 <R>/report/five_layer/index.html
        rec.abandoned = max(0, rec.episodes - rec.finished)
        _step(rec, "finished", episodes=rec.episodes, finished=rec.finished, success=rec.success,
              abandoned=rec.abandoned)

    # 5. 准入判定
    if rec.finished:
        d = decide(rec.success, rec.finished, baseline=baseline)
        rec.gate = asdict(d)
        _step(rec, "gate", verdict=d.verdict)

    if out_dir and not runner.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{dt.datetime.now():%Y%m%d_%H%M%S}_bmk_eval.json"
        path.write_text(json.dumps(asdict(rec), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        _step(rec, "record", path=str(path))
    return rec
