"""ekit：开发包的统一入口。在工作站上运行，按 envs/hosts.json 把命令分发到对应机器和环境。

  ekit hosts                                   机器一览（仿真机器的空闲 GPU）
  ekit doctor [--host H ...] [--deep]          各机器的环境检查；--deep 再跑 sim_self 的 bmk.sh doctor
  ekit setup --host H                          把开发包（含子模块）同步到 H，并检查那里的环境
  ekit test                                    开发包测试（轻量环境）
  ekit g2 test                                 g2_agent 子模块自己的测试
  ekit sim --host H -- <bmk.sh 参数…>          整体调用 sim_self：在 H 上 BMK_SITE=<站点> bash tools/bmk.sh …
  ekit bmk [--host H] -- <bmkgen.cli 参数…>    整体调用 create_bmk：在 H 上用 bmkgen 环境跑 python -m bmkgen.cli …
  ekit g1 -- <g1.sh 参数…>                     G1 真机跟人行走（只能在操作员的 Mac 上）
  ekit pipeline bmk-eval --host H (--package P | --project Y) [--track A|B] [--a2a-config C] [--filter RE] [--wait]
  ekit sync-submodules [--push]                子模块跟进上游 main：逐个测试，通过才前进

所有命令加 --dry-run 只打印将要执行的命令。
"""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import List

from .envs import Host, Manifest, Runner
from .upstream import REPO

SYNC_EXCLUDES = ("__pycache__", "*.pyc", ".pytest_cache", "._*", "/runs", "/.venv",
                 "/maxinsights_sim_self/configs/bmkgen", "/maxinsights_sim_self/out", "/create_bmk/.venv")


def _gpu_free(runner: Runner, h: Host) -> str:
    r = runner.run(h, ["nvidia-smi", "--query-gpu=index,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
                   timeout=40)
    if not r.ok:
        return f"unreachable ({(r.err or r.out).strip()[-80:]})"
    free = []
    rows = [x.split(",") for x in r.out.strip().splitlines() if x.strip()]
    for idx, mem, util in rows:
        if int(mem) < 3000 and int(util) < 5:
            free.append(idx.strip())
    return f"{len(free)}/{len(rows)} GPUs free: {' '.join(free) or '-'}"


def cmd_hosts(man: Manifest, runner: Runner, a) -> int:
    for h in man.hosts.values():
        line = f"{h.name:9s} {'local' if h.local else 'ssh ' + h.ssh:14s} roles={','.join(h.roles)}"
        if "sim" in h.roles and not runner.dry_run:
            line += "  " + _gpu_free(runner, h)
        print(line)
    return 0


def _check_python(man: Manifest, runner: Runner, h: Host, env: str) -> bool:
    e = man.envs[env]
    py = man.python(env, h)
    cwd = f"{h.kit_root}/{e['cwd']}" if e.get("cwd") else ""
    r = runner.run(h, [py, "-c", e["check"]], cwd=cwd, timeout=120)
    print(f"  {'ok ' if r.ok else 'BAD'} {env:7s} {py}" + ("" if r.ok else f"  -> {(r.err or r.out).strip()[-160:]}"))
    return r.ok


def cmd_doctor(man: Manifest, runner: Runner, a) -> int:
    bad = 0
    local_head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True).stdout.strip()
    for name in a.host or list(man.hosts):
        h = man.host(name)
        print(f"== {h.name}  ({h.notes})")
        r = runner.run(h, ["git", "-C", h.kit_root, "rev-parse", "--short", "HEAD"], timeout=40)
        if not r.ok:
            print(f"  BAD kit    {h.kit_root} not reachable or not a checkout (ekit setup --host {h.name})")
            bad += 1
            continue
        head = r.out.strip()
        same = head == local_head
        print(f"  {'ok ' if same else 'OLD'} kit    {h.kit_root} at {head}" + ("" if same else f" (control host at {local_head}: ekit setup --host {h.name})"))
        bad += not same
        for env in ("light", "bmkgen"):
            if env in h.roles:
                bad += not _check_python(man, runner, h, env)
        if "sim" in h.roles:
            print(f"  ..  sim    site {h.sim_site}, data {h.sim_root}; {_gpu_free(runner, h)}")
            if a.deep:
                r = runner.run(h, ["bash", "tools/bmk.sh", "doctor"], cwd=f"{h.kit_root}/maxinsights_sim_self",
                               env={"BMK_SITE": h.sim_site}, timeout=600)
                print("\n".join("     " + x for x in (r.out + r.err).strip().splitlines()[-25:]))
                bad += not r.ok
    print("all good" if not bad else f"{bad} problem(s)")
    return 1 if bad else 0


def sync_code(man: Manifest, runner: Runner, h: Host) -> None:
    """开发包检出（含 .git 与各子模块的工作区）同步到 h；只传代码，输出、缓存、venv 留在原地。"""
    ws = man.host(man.control_host)
    for parent, subs in man.nested_submodules.items():           # 子模块里运行时要用的子模块（如 sim_self/g2_agent）
        r = runner.run(ws, ["git", "-C", f"{ws.kit_root}/{parent}", "submodule", "update", "--init", "-q"] + subs,
                       timeout=1200)
        if not r.ok:
            raise SystemExit(f"init {parent}: {' '.join(subs)} failed: {r.err[-500:]}")
    for nested, top in man.nested_overrides.items():               # 嵌套子模块改用开发包顶层固定的版本
        src, dst = f"{ws.kit_root}/{top}", f"{ws.kit_root}/{nested}"
        r = runner.run(ws, ["bash", "-c", f"git -C {dst} fetch -q {src} HEAD && git -C {dst} checkout -q FETCH_HEAD"],
                       timeout=600)
        if not r.ok:
            raise SystemExit(f"override {nested} with {top} failed: {r.err[-500:]}")
    if h.local:
        return
    runner.run(h, ["mkdir", "-p", h.kit_root])
    argv = ["rsync", "-a", "--delete", "-z", "--timeout=300"] + [f"--exclude={x}" for x in SYNC_EXCLUDES] + \
           [f"{ws.kit_root}/", f"{h.ssh}:{h.kit_root}/"]
    r = runner.run(ws, argv, timeout=3600)
    if not r.ok:
        raise SystemExit(f"sync to {h.name} failed: {r.err[-500:]}")


def cmd_setup(man: Manifest, runner: Runner, a) -> int:
    h = man.host(a.host)
    sync_code(man, runner, h)
    print(f"code synced to {h.name}:{h.kit_root}")
    a.host = [h.name]
    a.deep = False
    return cmd_doctor(man, runner, a)


def _passthrough(runner: Runner, h: Host, argv: List[str], cwd: str, env=None) -> int:
    r = runner.run(h, argv, cwd=cwd, env=env, capture=False)
    return r.code


def cmd_test(man: Manifest, runner: Runner, a) -> int:
    h = man.host(a.host)
    return _passthrough(runner, h, [man.python("light", h), "-m", "pytest", "-q"], cwd=h.kit_root)


def cmd_g2(man: Manifest, runner: Runner, a) -> int:
    h = man.host(a.host)
    if a.what != "test":
        print("ekit g2 test")
        return 2
    return _passthrough(runner, h, [man.python("light", h), "-m", "pytest", "-q"], cwd=f"{h.kit_root}/g2_agent")


def cmd_sim(man: Manifest, runner: Runner, a) -> int:
    h = man.host(a.host)
    if "sim" not in h.roles:
        print(f"{h.name} does not run sims; sim hosts: {[x.name for x in man.sim_hosts()]}")
        return 2
    return _passthrough(runner, h, ["bash", "tools/bmk.sh"] + a.args, cwd=f"{h.kit_root}/maxinsights_sim_self",
                        env={"BMK_SITE": h.sim_site})


def cmd_bmk(man: Manifest, runner: Runner, a) -> int:
    h = man.host(a.host)
    return _passthrough(runner, h, [man.python("bmkgen", h), "-m", "bmkgen.cli"] + a.args,
                        cwd=f"{h.kit_root}/{man.envs['bmkgen']['cwd']}")


def cmd_g1(man: Manifest, runner: Runner, a) -> int:
    entry = REPO / man.envs["operator"]["entry"]
    if platform.system() != "Darwin" and not runner.dry_run:
        print("ekit g1 runs on the operator Mac (g1.sh speaks with macOS `say` and drives the GPU PC over `ssh gpu`).\n"
              f"On the Mac: bash {man.envs['operator']['entry']} " + " ".join(a.args) + "\n"
              "Every motion step needs a person on site to confirm (see the skill's SKILL.md).")
        return 2
    return _passthrough(runner, man.host(man.control_host), ["bash", str(entry)] + a.args, cwd=str(REPO))


def cmd_pipeline(man: Manifest, runner: Runner, a) -> int:
    from . import recipes
    from .pipelines import bmk_eval
    from .runtimes import A2A_RUNTIMES
    if a.name != "bmk-eval":
        print("pipelines: bmk-eval")
        return 2
    if a.recipe:                                   # 按菜谱选运行方式：Agent2Act 配置在 sim_self 的 g2_agent 子模块里
        r = recipes.load(a.recipe)
        problems = recipes.validate(r, check_tools=False)      # 命令行只有标准库；工具包由测试校验
        if problems or r.runtime not in A2A_RUNTIMES:
            print(f"recipe {r.name} cannot run in bmk-eval: {problems or r.runtime + ' is not an Agent2Act runtime'}")
            return 2
        a.a2a_config, a.track = f"../../g2_agent/{r.agent2act_config}", "A"
    rec = bmk_eval.run(man, runner, host=a.host, package=a.package or "", project=a.project or "", policy=a.policy,
                       track=a.track, a2a_config=a.a2a_config or "", followup=a.followup, gpus=a.gpus or "", filter=a.filter, deadline_h=a.deadline_h,
                       max_parallel=a.max_parallel, baseline=a.baseline, wait=a.wait, poll_s=a.poll_s,
                       sync_code=None if a.no_sync else (lambda h: sync_code(man, runner, h)),
                       out_dir=REPO / "runs" / "pipelines", resume=a.resume or "")
    print(json.dumps(asdict(rec), ensure_ascii=False, indent=1))
    if not a.wait:
        print(f"started {rec.run_id} on {rec.host}; follow with: ekit sim --host {rec.host} -- status {rec.run_id}")
    return 0


def cmd_sync_submodules(man: Manifest, runner: Runner, a) -> int:
    argv = ["bash", str(REPO / "scripts/sync_submodules.sh")] + (["--push"] if a.push else [])
    return _passthrough(runner, man.host(man.control_host), argv, cwd=str(REPO),
                        env={"PYTHON": man.python("light", man.host(man.control_host))})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ekit", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="print the commands instead of running them")
    p.add_argument("--echo", action="store_true", help="print each command before running it")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hosts").set_defaults(fn=cmd_hosts)
    d = sub.add_parser("doctor")
    d.add_argument("--host", action="append")
    d.add_argument("--deep", action="store_true")
    d.set_defaults(fn=cmd_doctor)
    s = sub.add_parser("setup")
    s.add_argument("--host", required=True)
    s.set_defaults(fn=cmd_setup)
    t = sub.add_parser("test")
    t.add_argument("--host")
    t.set_defaults(fn=cmd_test)
    g = sub.add_parser("g2")
    g.add_argument("what")
    g.add_argument("--host")
    g.set_defaults(fn=cmd_g2)
    for name, fn, need_host in (("sim", cmd_sim, True), ("bmk", cmd_bmk, False), ("g1", cmd_g1, False)):
        x = sub.add_parser(name)
        if name != "g1":
            x.add_argument("--host", required=need_host)
        x.add_argument("args", nargs=argparse.REMAINDER)
        x.set_defaults(fn=fn)
    pl = sub.add_parser("pipeline")
    pl.add_argument("name")
    pl.add_argument("--host", required=True)
    pl.add_argument("--package")
    pl.add_argument("--project")
    pl.add_argument("--policy", default="a2a", choices=("a2a",),
                    help="eval packages are played by the model agent; reference solutions live in create_bmk")
    pl.add_argument("--track", default="A", choices=("A", "B"), help="A = skill track (default), B = atomic control")
    pl.add_argument("--a2a-config", help="Agent2Act config (A track default g2crsb90d_gemini4argon_skill.json)")
    pl.add_argument("--recipe", help="pick the agent by recipe (embodied_kit/recipes/*.json), e.g. "
                                     "gemini4_hierarchical_g2, g2_code_policy_gemini4; sets --a2a-config")
    pl.add_argument("--filter", default=".")
    pl.add_argument("--deadline-h", type=float, default=6.0)
    pl.add_argument("--max-parallel", type=int, default=0)
    pl.add_argument("--baseline", type=float)
    pl.add_argument("--wait", action="store_true")
    pl.add_argument("--poll-s", type=float, default=60.0)
    pl.add_argument("--no-sync", action="store_true", help="skip syncing the kit checkout to the sim host")
    pl.add_argument("--resume", metavar="RUN_ID", help="the batch is already running: only wait, judge and record")
    pl.add_argument("--gpus", help='only these GPUs on the sim host, e.g. "0 3" (other sessions use the rest)')
    pl.add_argument("--followup", default="auto", choices=("auto", "0", "1"),
                    help="sim_self diagnostic follow-up batches after an A-track batch (auto = sim_self default)")
    pl.set_defaults(fn=cmd_pipeline)
    ss = sub.add_parser("sync-submodules")
    ss.add_argument("--push", action="store_true")
    ss.set_defaults(fn=cmd_sync_submodules)
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if getattr(a, "args", None) and a.args[:1] == ["--"]:
        a.args = a.args[1:]
    return a.fn(Manifest(), Runner(dry_run=a.dry_run, echo=a.echo), a)


if __name__ == "__main__":
    sys.exit(main())
