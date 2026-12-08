"""g1_tasks 工具包：规格与 robot_team_skill 里的 g1.sh 一致；会动的工具没有现场确认就被网关拒绝。"""
import re

import pytest

from conftest import ROOT
from embodied_kit.gateway import Contract, ContractError
from embodied_kit.tools import resolve
from embodied_kit.tools.g1_tasks import DRIVER, SKILL

G1SH = ROOT / SKILL / DRIVER


def _subcommands():
    if not G1SH.is_file():
        pytest.skip("robot_team_skill submodule not checked out")
    text = G1SH.read_text(encoding="utf-8")
    body = text.split('case $cmd in', 1)[1]
    return set(re.findall(r"^\s{2}([a-z]+)\)", body, flags=re.M))


def test_every_tool_maps_to_a_g1sh_subcommand_and_back():
    subs = _subcommands()
    used = {s.invoke.split()[1] for s in resolve(["g1_tasks.*"])}
    assert used == subs


def test_tool_args_appear_in_invoke():
    for s in resolve(["g1_tasks.*"]):
        for arg in s.parameters["properties"]:
            assert "{" + arg + "}" in s.invoke, (s.name, arg)


def test_motion_tools_need_confirmation_and_stop_never_does():
    specs = {s.name: s for s in resolve(["g1_tasks.*"])}
    for name in ("follow_walk_mode", "follow_run"):
        assert specs[name].moves_robot and specs[name].needs_confirmation
    assert specs["follow_stop"].moves_robot and not specs["follow_stop"].needs_confirmation
    for name in ("follow_check", "follow_lock", "follow_rehearse", "follow_mock"):
        assert not specs[name].moves_robot and not specs[name].needs_confirmation


def test_gateway_blocks_unconfirmed_motion():
    c = Contract.build("formal", "g1_dex3", "coding_agent", resolve(["g1_tasks.*"]))
    with pytest.raises(ContractError, match="confirmation"):
        c.check("follow_run", {"lock_dir": "runs/x_lock", "seconds": 60})
    c.check("follow_run", {"lock_dir": "runs/x_lock", "seconds": 60}, confirmed=True)
    c.check("follow_stop", {})
    c.check("follow_lock", {"out_jpg": "lock.jpg"})


def test_g1_tasks_only_for_g1_and_code_running_runtimes():
    with pytest.raises(ContractError):
        Contract.build("formal", "g2_crsb_90d", "coding_agent", resolve(["g1_tasks.*"]))
    with pytest.raises(ContractError):
        Contract.build("formal", "g1_dex3", "step_policy", resolve(["g1_tasks.follow_run"]))
