import json

import pytest

from embodied_kit.core.schemas import ToolResult
from embodied_kit.gateway import Budget, BudgetExhausted, Contract, ContractError, TraceWriter, sanitize, skill_log_stats
from embodied_kit.tools import resolve


def test_g2_pack_matches_atom_code():
    from skills.atoms import ALLOWED_ARGS, ATOMS
    from skills.instructions import ATOM_LIST
    specs = {s.name: s for s in resolve(["g2.*"])}
    assert list(specs) == list(ATOM_LIST)
    for name in ATOMS:
        assert set(specs[name].parameters["properties"]) == set(ALLOWED_ARGS[name])
        assert specs[name].description
    assert specs["reach"].failures == ("ik_unreachable", "blocked", "no_depth")
    assert "inserted_m" not in specs["insert"].failures
    assert specs["navigate_to"].source == "g2_agent/navigation/navigator.py"


def test_mcp_shape():
    m = resolve(["g2.reach"])[0].to_mcp()
    assert set(m) == {"name", "description", "inputSchema"}
    json.dumps(m)


def test_contract_rejects_unknown_tool_and_args():
    c = Contract.build("exploration", "g2_crsb_90d", "step_policy", resolve(["g2.*"]))
    c.check("reach", {"arm": "left", "point": {"base": [0.5, 0, 0.8]}})
    with pytest.raises(ContractError):
        c.check("teleport", {})
    with pytest.raises(ContractError):
        c.check("reach", {"arm": "left", "object_pose": [1, 2, 3]})


def test_contract_rejects_tools_for_other_robots():
    with pytest.raises(ContractError):
        Contract.build("exploration", "g1_dex3", "step_policy", resolve(["g2.reach"]))


def test_sanitize_strips_private_fields_and_paths():
    reply = {"ok": True, "reward": 1.0, "info": {"Seed": 3, "layout_id": "L7", "frames": ["/home/yelin/x.png", "f.png"]},
             "steps": [{"score": 0.5, "result": "executed"}]}
    out = sanitize(reply, hidden_prefixes=["/home/yelin/"])
    assert out == {"ok": True, "info": {"frames": ["<hidden>", "f.png"]}, "steps": [{"result": "executed"}]}


def test_budget():
    b = Budget(2)
    b.charge(); b.charge()
    with pytest.raises(BudgetExhausted):
        b.charge()
    assert Budget().left == float("inf")


def test_tool_result_failure_needs_reason():
    with pytest.raises(ValueError):
        ToolResult("failed")
    ToolResult("failed", reason="blocked", message="stopped 4 cm before the target")


def test_trace_and_skill_log_stats(tmp_path):
    TraceWriter(tmp_path / "t.jsonl").write("tool_call", tool="reach")
    assert json.loads((tmp_path / "t.jsonl").read_text())["kind"] == "tool_call"
    log = tmp_path / "skill_log.jsonl"
    rows = [{"event": "issued"}, {"event": "finished", "skill": "reach", "result": "executed"},
            {"event": "finished", "skill": "reach", "result": "failed", "reason": "ik_unreachable"},
            {"event": "finished", "skill": "close_gripper", "result": "failed", "reason": "closed_empty"}]
    log.write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n")
    st = skill_log_stats([log])
    assert st["reach"] == {"executed": 1, "failed": 1, "ik_unreachable": 1}
    assert st["close_gripper"]["closed_empty"] == 1
