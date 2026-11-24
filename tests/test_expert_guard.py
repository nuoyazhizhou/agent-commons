"""``tools/mount.py`` 单测：合成规则、漂移检出、写穿防御、退出码三态。

沿用 cw-alm 的 ``tests/test_packages_guard.py`` 先例：fixture 全部 tmp_path 临时构建，
除 ``test_real_pool_covers_declared`` 外不依赖真实仓库文件。

缺陷回归锚（都是本仓真实发生过的事故）：

* **写穿 SSOT**——旧方案用 Windows Junction 把落点技能指回公共池，``shutil.copy2``
  往 ``落点/skills/X/SKILL.md`` 写会直接改池内文件，``apply`` 的「删多余」更会删源文件。
  ``test_walk_does_not_follow_links`` / ``test_diff_reports_residual_link`` 锁死剪枝行为。
* **副本漂移**——包内 README 写着「5 个是 Junction」，实测 7 个全是实副本，cache 落点
  还比 marketplaces 旧一版。``test_apply_then_diff_is_clean`` 把「铺完即一致」变成断言。
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_TOOL = _REPO_ROOT / "tools" / "mount.py"

# 用 importlib 而非 `from tools import ...`：不给仓库强加包化（``__init__.py``），
# 也避免顶层名 ``tools`` 与其他同名包冲突。
_spec = importlib.util.spec_from_file_location("cw_mount", _TOOL)
mount = importlib.util.module_from_spec(_spec)
# 必须先注册进 sys.modules 再 exec_module：否则模块内的 dataclass/注解反查会失败
# （与 cw-alm 同一处坑，见其 test_packages_guard.py 注释）。
sys.modules[_spec.name] = mount
_spec.loader.exec_module(mount)

EXPERT = "demo-team"


def _plugin(agents=("lead", "worker"), skills=("skill-a",), expert_type="team") -> dict:
    """构造最小 plugin.json；team 型的 leadAgent/agentName 保持自洽。"""
    data = {
        "name": EXPERT,
        "version": "1.2.3",
        "agents": [f"./agents/{a}.md" for a in agents],
        "skills": [f"./skills/{s}" for s in skills],
        "expertType": expert_type,
        "agentName": "lead",
    }
    if expert_type == "team":
        data["teamInfo"] = {"leadAgent": "lead", "memberAgents": list(agents[1:])}
    return data


@pytest.fixture
def pool(tmp_path, monkeypatch):
    """造一个「池 + 元数据」的仓，并把 mount 的四个根指向它。"""
    agents = tmp_path / "agents"
    skills = tmp_path / "skills"
    experts = tmp_path / "experts"
    root = experts / EXPERT
    (root / ".codebuddy-plugin").mkdir(parents=True)
    (root / "avatars").mkdir()
    (root / "avatars" / "team.png").write_bytes(b"\x89PNG")
    (root / "avatars" / ".gitkeep").write_text("", encoding="utf-8")
    (root / "README.md").write_text("r", encoding="utf-8")
    (agents).mkdir()
    for name in ("lead", "worker"):
        (agents / f"{name}.md").write_text(f"# {name}", encoding="utf-8")
    (skills / "skill-a" / "references").mkdir(parents=True)
    (skills / "skill-a" / "SKILL.md").write_text("s", encoding="utf-8")
    (skills / "skill-a" / "references" / "r.md").write_text("x", encoding="utf-8")

    monkeypatch.setattr(mount, "AGENTS_ROOT", agents)
    monkeypatch.setattr(mount, "SKILLS_ROOT", skills)
    monkeypatch.setattr(mount, "EXPERTS_ROOT", experts)
    _write_plugin(root, _plugin())
    _write_settings(root, "lead")
    return tmp_path


def _write_plugin(root: Path, data: dict) -> None:
    (root / ".codebuddy-plugin" / "plugin.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )


def _write_settings(root: Path, agent: str) -> None:
    (root / "settings.json").write_text(json.dumps({"agent": agent}), encoding="utf-8")


def _expert_root(tmp_path: Path) -> Path:
    return tmp_path / "experts" / EXPERT


def test_plan_merges_metadata_pool_agents_and_skills(pool):
    """合成结果必须同时含元数据、池内人格、池内技能整目录。"""
    plan = mount.expert_plan(EXPERT)
    assert plan[".codebuddy-plugin/plugin.json"].is_file()
    assert "avatars/team.png" in plan
    assert "avatars/.gitkeep" in plan
    assert "README.md" in plan and "settings.json" in plan
    assert "agents/lead.md" in plan and "agents/worker.md" in plan
    assert "skills/skill-a/SKILL.md" in plan
    assert "skills/skill-a/references/r.md" in plan


def test_unlisted_pool_entry_not_in_plan(pool):
    """池里多出来的技能不该被塞进包：plugin.json 的列表是筛选器。"""
    (pool / "skills" / "spare").mkdir()
    (pool / "skills" / "spare" / "SKILL.md").write_text("z", encoding="utf-8")
    assert not any(k.startswith("skills/spare/") for k in mount.expert_plan(EXPERT))


def test_declared_agent_missing_in_pool(pool):
    """声明了池里没有的人格 → 硬失败，不许静默跳过（否则落点缺人却校验通过）。"""
    root = _expert_root(pool)
    _write_plugin(root, _plugin(agents=("lead", "ghost")))
    with pytest.raises(FileNotFoundError, match="agents/ghost.md"):
        mount.expert_plan(EXPERT)


def test_declared_skill_missing_in_pool(pool):
    root = _expert_root(pool)
    _write_plugin(root, _plugin(skills=("skill-ghost",)))
    with pytest.raises(FileNotFoundError, match="skills/skill-ghost"):
        mount.expert_plan(EXPERT)


def test_team_requires_settings_json(pool):
    """team 型缺 settings.json → 合成期就报，不等宿主拒绝加载。"""
    (_expert_root(pool) / "settings.json").unlink()
    with pytest.raises(FileNotFoundError, match="settings.json"):
        mount.expert_plan(EXPERT)


def test_team_settings_agent_must_match_agent_name(pool):
    _write_settings(_expert_root(pool), "worker")
    with pytest.raises(ValueError, match="不一致"):
        mount.expert_plan(EXPERT)


def test_team_member_must_be_declared(pool):
    """memberAgents 里的人没写进 agents 声明 → 报错（否则团队元数据指向不存在的文件）。"""
    data = _plugin(agents=("lead",))
    data["teamInfo"]["memberAgents"] = ["worker"]
    _write_plugin(_expert_root(pool), data)
    with pytest.raises(ValueError, match="worker"):
        mount.expert_plan(EXPERT)


def test_non_team_expert_needs_no_settings(pool):
    """单人型专家不要求 settings.json——约束只对 team 型成立。"""
    (_expert_root(pool) / "settings.json").unlink()
    _write_plugin(_expert_root(pool), _plugin(expert_type="solo"))
    assert "agents/lead.md" in mount.expert_plan(EXPERT)


def test_diff_reports_missing_changed_and_extra(pool):
    """三类漂移都要单独报，不能只报一种就短路。"""
    plan = mount.expert_plan(EXPERT)
    dest = pool / "dest"
    mount.apply(plan, dest)
    assert mount.diff(plan, dest) == []

    (dest / "agents" / "worker.md").unlink()  # 缺失
    (dest / "README.md").write_text("drifted", encoding="utf-8")  # 内容不同
    (dest / "stale.txt").write_text("x", encoding="utf-8")  # 多余

    problems = mount.diff(plan, dest)
    assert any(p.startswith("缺失 agents/worker.md") for p in problems)
    assert any(p.startswith("内容不同 README.md") for p in problems)
    assert any(p.startswith("多余 stale.txt") for p in problems)


def test_diff_on_absent_dest_is_drift(pool):
    """落点整个不存在也算漂移（否则首装会被判成「已一致」）。"""
    assert mount.diff(mount.expert_plan(EXPERT), pool / "nowhere")


def test_apply_then_diff_is_clean_and_idempotent(pool):
    """铺完即一致；再铺一次结果不变（幂等）。"""
    plan = mount.expert_plan(EXPERT)
    dest = pool / "dest"
    written, stripped = mount.apply(plan, dest)
    assert written == len(plan) and stripped == []
    assert mount.diff(plan, dest) == []
    mount.apply(plan, dest)
    assert mount.diff(plan, dest) == []


def test_apply_removes_extra_files(pool):
    """计划外文件必须清掉，否则落点越滚越脏且永远「不一致」。"""
    plan = mount.expert_plan(EXPERT)
    dest = pool / "dest"
    mount.apply(plan, dest)
    (dest / "agents" / "leftover.md").write_text("x", encoding="utf-8")
    mount.apply(plan, dest)
    assert not (dest / "agents" / "leftover.md").exists()


def test_walk_does_not_follow_links(pool, monkeypatch):
    """``_walk`` 遇链接即剪枝：这是「不写穿 SSOT」与「不误判一致」的共同前提。

    真实 Junction 需要建链权限（CI 上通常没有），故用 monkeypatch 把指定目录伪装成链接，
    只验证遍历语义：既不进目录，也不会把目标里的文件算成自己的一部分。
    """
    base = pool / "dest"
    target = pool / "pool-target"
    target.mkdir()
    (target / "inside.md").write_text("x", encoding="utf-8")
    (base / "skills").mkdir(parents=True)
    fake_link = base / "skills" / "skill-a"
    fake_link.mkdir()
    (fake_link / "SKILL.md").write_text("s", encoding="utf-8")

    real_is_link = mount._is_link
    monkeypatch.setattr(mount, "_is_link", lambda p: True if p == fake_link else real_is_link(p))
    entries = mount._walk(base)
    rels = {rel.as_posix() for _, rel in entries}
    assert "skills/skill-a" in rels  # 链接本身被记录
    assert "skills/skill-a/SKILL.md" not in rels  # 但没有穿进去


def test_diff_reports_residual_link(pool, monkeypatch):
    """落点残留链接必须单独报「会写穿 SSOT」，不能默默当作已一致。"""
    plan = mount.expert_plan(EXPERT)
    dest = pool / "dest"
    mount.apply(plan, dest)
    fake_link = dest / "skills" / "skill-a"
    real_is_link = mount._is_link
    monkeypatch.setattr(mount, "_is_link", lambda p: True if p == fake_link else real_is_link(p))
    assert any("残留链接" in p for p in mount.diff(plan, dest))


def test_usage_error_returns_64(pool):
    """argparse 的 SystemExit 必须转成 64，否则「用法错」与「发现漂移」分不开。"""
    assert mount.main(["--nope"]) == mount.EXIT_USAGE


def test_check_reports_drift_as_exit_2(pool, monkeypatch):
    """--check 在落点缺失时返 2（非 0）：路径打错不许静默假绿。"""
    monkeypatch.setattr(mount, "WB_MARKET", pool / "market")
    monkeypatch.setattr(mount, "WB_CACHE", pool / "cache")
    assert mount.main(["--check", "--expert", EXPERT]) == mount.EXIT_VIOLATION


def test_apply_then_check_returns_0(pool, monkeypatch):
    """两处落点（market + cache）都铺完，--check 才返 0。"""
    monkeypatch.setattr(mount, "WB_MARKET", pool / "market")
    monkeypatch.setattr(mount, "WB_CACHE", pool / "cache")
    assert mount.main(["--apply", "--expert", EXPERT]) == mount.EXIT_OK
    assert (pool / "market" / EXPERT / "settings.json").is_file()
    assert (pool / "cache" / EXPERT / "1.2.3" / "settings.json").is_file()
    assert mount.main(["--check", "--expert", EXPERT]) == mount.EXIT_OK


def test_real_pool_covers_declared():
    """真实仓自检：声明的每个 agent/skill 都能在池里找到（防止改名后留下断链）。"""
    names = mount.discover()
    assert names, "experts/ 下应有至少一个含 plugin.json 的专家包"
    for name in names:
        plan = mount.expert_plan(name)
        assert f"agents/{name}-team-lead.md" in plan or any(k.startswith("agents/") for k in plan)
        assert any(k.startswith("skills/") for k in plan)
        assert "settings.json" in plan
