import pytest

from conftest import CODES
from embodied_kit.core.schemas import (Action, BaseCommand, EefPose, GripperCommand, HandCommand, JointTargets,
                                       PostureCommand, RobotSpec)
from embodied_kit.embodiments import available, build_spec, load_spec
from embodied_kit.embodiments.profiles import PROFILES
from embodied_kit.embodiments.safety import check_action, fatal


def test_specs_generated_for_every_profile():
    assert set(available()) == set(PROFILES)


def test_g2_parts():
    s = load_spec("g2_crsb_90d")
    assert len(s.part("left_arm").joints) == 7 and len(s.part("right_arm").joints) == 7
    assert s.part("left_gripper").granularity == ("semantic",)
    assert [c.name for c in s.cameras] == ["head", "hand_left", "hand_right"]
    assert s.source["urdf_sha256"]


def test_g1_dex3_hands_are_joint_level():
    s = load_spec("g1_dex3")
    for side in ("left", "right"):
        hand = s.part(f"{side}_hand")
        assert hand.kind == "hand" and "joint" in hand.granularity
        assert len(hand.joints) == 7
        assert {j.split("_hand_")[1] for j in hand.joints} == {
            "thumb_0_joint", "thumb_1_joint", "thumb_2_joint", "index_0_joint", "index_1_joint",
            "middle_0_joint", "middle_1_joint"}
        for jn in hand.joints:
            j = s.joint(jn)
            assert j.lower is not None and j.upper is not None and j.lower < j.upper
    assert s.part("legs").granularity == ("semantic",)      # 步行交给 SONIC，agent 不给腿部关节目标


def test_spec_roundtrip():
    s = load_spec("g1_dex3")
    assert RobotSpec.from_dict(s.to_dict()) == s


@pytest.mark.parametrize("name", sorted(PROFILES))
def test_specs_match_urdf_when_available(name):
    urdf = CODES / PROFILES[name]["default_urdf"]
    if not urdf.exists():
        pytest.skip(f"{urdf} not on this machine")
    assert build_spec(name, urdf, PROFILES[name]["default_urdf"]) == load_spec(name)


def _mid(spec, part):
    return [(spec.joint(j).lower + spec.joint(j).upper) / 2 for j in spec.part(part).joints]


def test_hand_joint_targets_within_limits_pass():
    s = load_spec("g1_dex3")
    a = Action([JointTargets("left_hand", [_mid(s, "left_hand")] * 3)])
    _, vs = check_action(s, a)
    assert vs == []


def test_hand_joint_out_of_limit_rejected_or_clamped():
    s = load_spec("g1_dex3")
    row = _mid(s, "right_hand")
    hi = s.joint(s.part("right_hand").joints[0]).upper
    row[0] = hi + 0.5
    a = Action([JointTargets("right_hand", [row])])
    _, vs = check_action(s, a)
    assert [v.code for v in fatal(vs)] == ["position_limit"]
    out, vs = check_action(s, a, mode="clamp")
    assert fatal(vs) == [] and out.commands[0].positions[0][0] == hi
    assert a.commands[0].positions[0][0] == hi + 0.5       # 原动作不被改


def test_hand_velocity_limit():
    s = load_spec("g1_dex3")
    j0 = s.joint(s.part("left_hand").joints[0])
    r1 = _mid(s, "left_hand")
    r2 = list(r1)
    r2[0] = r1[0] + j0.velocity * 2 / s.control_hz        # 一步走了两倍速度上限
    _, vs = check_action(s, Action([JointTargets("left_hand", [r1, r2])]))
    assert "velocity_limit" in [v.code for v in vs]


def test_wrong_shape_and_granularity():
    g1, g2 = load_spec("g1_dex3"), load_spec("g2_crsb_90d")
    _, vs = check_action(g1, Action([JointTargets("left_hand", [[0.0] * 6])]))
    assert vs[0].code == "shape"
    _, vs = check_action(g1, Action([JointTargets("legs", [[0.0] * 12])]))
    assert vs[0].code == "granularity"
    _, vs = check_action(g2, Action([JointTargets("left_gripper", [[0.0]])]))
    assert vs[0].code == "granularity"
    _, vs = check_action(g2, Action([JointTargets("nope", [[0.0]])]))
    assert vs[0].code == "unknown_part"


def test_semantic_commands():
    g1, g2 = load_spec("g1_dex3"), load_spec("g2_crsb_90d")
    ok = Action([HandCommand("left_hand", "pinch", "light"), BaseCommand("legs", "goal", [1.0, 0.0, 90.0]),
                 PostureCommand("waist", preset="normal")])
    assert check_action(g1, ok)[1] == []
    assert check_action(g2, Action([GripperCommand("right_gripper", 0.5),
                                    EefPose("left_arm", [[0.4, 0.2, 0.9, 0, 0, 0, 1]])]))[1] == []
    _, vs = check_action(g2, Action([GripperCommand("right_gripper", 1.5)]))
    assert vs[0].code == "value"
    _, vs = check_action(g1, Action([HandCommand("left_hand", "wave")]))
    assert vs[0].code == "granularity"


def test_action_json_roundtrip():
    a = Action([JointTargets("left_hand", [[0.1] * 7], max_effort=[1.0] * 7), HandCommand("right_hand", "power")],
               dt=0.02)
    assert Action.from_dict(a.to_dict()) == a
