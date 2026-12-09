"""环境清单与命令分发（设计：各模块保留自己的环境，开发包只负责"在哪台机器、用哪个环境、跑哪个入口"）。

- hosts.json 记录机器（工作站 / devbox）、每个环境家族在各机器上的解释器，以及仿真站点。
- Runner 把一条命令放到目标机器上执行：本机直接跑，其他机器经 ssh（目录、环境变量都在远端设置）。
  重环境（Isaac 仿真）不在这里启动，而是交给 sim_self / create_bmk 自己的站点机制与常驻 worker。
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

MANIFEST = Path(__file__).resolve().parent / "hosts.json"


@dataclass(frozen=True)
class Host:
    name: str
    ssh: Optional[str]
    kit_root: str
    roles: tuple
    sim_site: str = ""
    sim_root: str = ""
    notes: str = ""

    @property
    def local(self) -> bool:
        return self.ssh is None


@dataclass
class Result:
    argv: List[str]
    code: int
    out: str = ""
    err: str = ""

    @property
    def ok(self) -> bool:
        return self.code == 0


class Manifest:
    def __init__(self, path: Path = MANIFEST):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.control_host = raw["control_host"]
        self.hosts: Dict[str, Host] = {
            n: Host(name=n, ssh=h.get("ssh"), kit_root=h["kit_root"], roles=tuple(h.get("roles", ())),
                    sim_site=h.get("sim_site", ""), sim_root=h.get("sim_root", ""), notes=h.get("notes", ""))
            for n, h in raw["hosts"].items()}
        self.envs: Dict[str, dict] = raw["envs"]
        self.nested_submodules: Dict[str, List[str]] = {
            k: v for k, v in raw.get("nested_submodules", {}).items() if not k.startswith("_")}
        self.nested_overrides: Dict[str, str] = {
            k: v for k, v in raw.get("nested_overrides", {}).items() if not k.startswith("_")}

    def host(self, name: Optional[str]) -> Host:
        name = name or self.control_host
        if name not in self.hosts:
            raise KeyError(f"unknown host {name!r} (known: {sorted(self.hosts)})")
        return self.hosts[name]

    def sim_hosts(self) -> List[Host]:
        return [h for h in self.hosts.values() if "sim" in h.roles]

    def python(self, env: str, host: Host) -> str:
        e = self.envs[env]
        if e.get("kind") != "python":
            raise ValueError(f"env {env} is not a python env")
        table = e["python"]
        return table.get(host.name) or table["*"]


def remote_command(host: Host, argv: Sequence[str], cwd: str = "", env: Optional[Dict[str, str]] = None) -> List[str]:
    """把 argv 包成在 host 上执行的命令（本机返回 argv 本身，cwd / env 由 Runner 设置）。"""
    if host.local:
        return list(argv)
    parts = []
    if cwd:
        parts.append(f"cd {shlex.quote(cwd)} &&")
    for k, v in (env or {}).items():
        parts.append(f"{k}={shlex.quote(v)}")
    parts.append(" ".join(shlex.quote(a) for a in argv))
    return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", host.ssh, " ".join(parts)]


class Runner:
    """dry_run=True 时只记录命令不执行（测试、--dry-run 用）。"""

    def __init__(self, dry_run: bool = False, echo: bool = False):
        self.dry_run = dry_run
        self.echo = echo
        self.log: List[List[str]] = []

    def run(self, host: Host, argv: Sequence[str], cwd: str = "", env: Optional[Dict[str, str]] = None,
            capture: bool = True, timeout: Optional[float] = None) -> Result:
        cmd = remote_command(host, argv, cwd, env)
        self.log.append(cmd)
        if self.echo or self.dry_run:
            print("$ " + " ".join(shlex.quote(c) for c in cmd), flush=True)
        if self.dry_run:
            return Result(cmd, 0)
        full_env = None
        if host.local and env:
            full_env = {**os.environ, **env}
        # errors=replace：远端输出可能被按字节截断（如 sim_self status 的 cut -c1-60 切开中文），不能因此崩
        try:
            p = subprocess.run(cmd, cwd=(cwd or None) if host.local else None, env=full_env, text=True,
                               encoding="utf-8", errors="replace", capture_output=capture, timeout=timeout)
        except subprocess.TimeoutExpired:                    # 机器连不上 / 命令卡住：当作失败返回，不崩
            return Result(cmd, 124, "", f"timed out after {timeout} s")
        return Result(cmd, p.returncode, p.stdout or "", p.stderr or "")
