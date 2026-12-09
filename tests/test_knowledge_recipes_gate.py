import pytest

from embodied_kit import knowledge, recipes
from embodied_kit.knowledge import KNOWLEDGE_DIR, frontmatter, load_catalog, select
from embodied_kit.learning import GatePolicy, decide, wilson_interval
from embodied_kit.runtimes import RUNTIMES


# ---------------------------------------------------------------- 知识

def test_catalog_paths_exist_and_cover_all_skill_files():
    cat = load_catalog()
    internal = {s.file().resolve() for s in cat if not s.external}
    assert internal == {p.resolve() for p in (KNOWLEDGE_DIR / "skills").rglob("SKILL.md")}
    for s in cat:
        assert s.file().is_file(), s.id
        assert frontmatter(s.text()).get("name"), s.id


def test_rax_skills_registered_in_place_from_the_fork_submodule():
    rax = [s for s in load_catalog() if s.id.startswith("rax/")]
    assert len(rax) == 9 and all(s.external and s.path.startswith("third_party/rax/agent_skills/") for s in rax)
    assert not any("/control/" in s.path for s in rax)              # RoboDojo / BEHAVIOR 专用层不登记
    assert not (KNOWLEDGE_DIR / "skills" / "rax").exists()           # 不再保留复制件


def test_robot_team_skill_only_robot_skills_registered():
    ids = {s.id for s in load_catalog()}
    assert "robot_team/g1-follow-person" in ids
    assert not any("cloud-lab-access" in i or "git-account-routing" in i for i in ids)
    follow = knowledge.get("robot_team/g1-follow-person")
    assert follow.external and frontmatter(follow.text())["name"] == "g1-follow-person"
    assert follow.applies_to("g1_dex3", "coding_agent") and not follow.applies_to("g2_crsb_90d", "coding_agent")
    assert not follow.applies_to("g1_dex3", "step_policy")


def test_g2_skill_doc_is_byte_identical_to_a_track_prompt():
    from scripts.gen_g2_skill_doc import body_of
    from skills.instructions import SKILL_INSTRUCTIONS
    assert body_of(knowledge.get("g2/robot-interface").text()) == SKILL_INSTRUCTIONS(True, True)


def test_rax_skills_only_for_coding_agent():
    step = {s.id for s in select("g2_crsb_90d", "step_policy")}
    assert step == {"g2/robot-interface"}
    coding = {s.id for s in select("g2_crsb_90d", "coding_agent")}
    assert "rax/task/experience-memory" in coding and "g2/robot-interface" in coding
    assert {s.id for s in select("g1_dex3", "step_policy")} == set()


# ---------------------------------------------------------------- 菜谱

@pytest.mark.parametrize("name", recipes.names())
def test_recipes_validate(name):
    r = recipes.load(name)
    assert recipes.validate(r) == []
    assert r.runnable == (RUNTIMES.get(r.runtime).status == "available")


def test_runnable_recipes_and_runtime_sidecars():
    runnable = {n for n in recipes.names() if recipes.load(n).runnable}
    assert runnable == {"g2_a_track_gemini4", "g2_a_track_opus55", "gemini4_hierarchical_g2", "g2_code_policy_gemini4"}
    assert recipes.load("gemini4_hierarchical_g2").runtime == "hierarchical"
    assert recipes.load("g2_code_policy_gemini4").runtime == "code_policy"
    for name in ("hierarchical", "code_policy"):
        info = RUNTIMES.get(name)
        assert info.status == "available" and info.lineage and info.sidecar_runtime == name


def test_recipe_rejects_config_without_matching_sidecar():
    r = recipes.load("gemini4_hierarchical_g2")
    from dataclasses import replace
    bad = replace(r, agent2act_config="configs/agent2act/g2crsb90d_gemini4argon_skill.json")   # 没有 .runtime.json
    assert any("runtime.json" in p for p in recipes.validate(bad))


# ---------------------------------------------------------------- 准入判据

def test_wilson_known_values():
    lo, hi = wilson_interval(40, 50)
    assert round(lo, 3) == 0.670 and round(hi, 3) == 0.888
    assert wilson_interval(0, 50)[0] == 0.0 and wilson_interval(50, 50)[1] == 1.0


def test_gate_no_baseline():
    assert decide(40, 50).verdict == "promote"           # 80%，下界 0.67
    assert decide(39, 50).verdict == "reject"            # 78%
    assert decide(10, 10).verdict == "insufficient"


def test_gate_with_baseline():
    assert decide(45, 50, baseline=0.60).verdict == "promote"     # +30 pp，下界 0.79 ≥ 0.60
    assert decide(34, 50, baseline=0.62).verdict == "extend"      # +6 pp
    assert decide(68, 100, baseline=0.62).verdict == "reject"     # 追加到 100 后仍不够
    assert decide(25, 50, baseline=0.60).verdict == "reject"      # 低于基线


def test_gate_real_robot_needs_20_and_never_extends():
    assert decide(15, 15, real_robot=True).verdict == "insufficient"
    assert decide(17, 20, baseline=0.60, real_robot=True).verdict == "promote"
    assert decide(14, 20, baseline=0.62, real_robot=True).verdict == "reject"


def test_policy_defaults_match_design():
    p = GatePolicy()
    assert (p.n_sim, p.n_sim_extended, p.n_real, p.margin, p.abs_min_rate, p.abs_min_lower) == (50, 100, 20, 0.10, 0.80, 0.65)
