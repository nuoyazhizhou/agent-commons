# -*- coding: utf-8 -*-
"""把公共池（``agents/`` + ``skills/``）与专家元数据合成完整专家包，挂载到 WorkBuddy，并检出轨。

为什么需要它：WorkBuddy 只从固定路径加载专家包（``~/.workbuddy/plugins/marketplaces/*/plugins/*``
与 ``cache/*/<ver>/``），**仓库本身不能当加载路径**；而专家包又要求 ``agents/``、``skills/``
在包目录内。于是本仓的形态定为：

    仓内：``agents/`` 与 ``skills/`` 是唯一副本（公共池），``experts/<name>/`` 只放元数据
    落点：池 + 元数据**合成**成完整包（``_expert_plan`` 负责合成）

这样兜住了本仓历史上真实发生过的两种事故：

1. **副本漂移**——包内技能曾是人工拷贝或 Windows Junction，README 写着「5 个是 Junction」，
   实测 7 个全是实副本，且 ``cache`` 落点的 README 比 ``marketplaces`` 旧一版；
2. **写穿 SSOT**——若落点里留着 Junction，往 ``落点/skills/X/SKILL.md`` 复制会写进池子，
   ``apply`` 的「删计划外文件」更会直接删池内文件。故本工具在铺之前先``_strip_junctions``。

``--check`` 是主入口：只读比对哈希，不落盘，可进 CI。发现漂移返 2。

用法：
    python tools/mount.py --check                # 只报告（CI 用）
    python tools/mount.py --apply                # 写入两个落点
    python tools/mount.py --check --json
    python tools/mount.py --export dist          # 只合成到本地目录，供打包分发

退出码三态：0=一致/成功，2=漂移或前置缺失，64=用法错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_VIOLATION = 2
EXIT_USAGE = 64

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENTS_ROOT = REPO_ROOT / "agents"
SKILLS_ROOT = REPO_ROOT / "skills"
EXPERTS_ROOT = REPO_ROOT / "experts"

WB_HOME = Path.home() / ".workbuddy"
WB_MARKET = WB_HOME / "plugins" / "marketplaces" / "my-experts" / "plugins"
WB_CACHE = WB_HOME / "plugins" / "cache" / "my-experts"
VSCODE_SKILLS = Path.home() / ".copilot" / "skills"

PORTABLE_HOSTS = {
    "qoder-cn": (".qoder-cn", ".qoder"),
    "qoder": (".qoder", ".qoder"),
    "claude": (".claude", ".claude"),
    "cursor": (".cursor", ".cursor"),
    "kiro": (".kiro", ".kiro"),
    "opencode": (".config/opencode", ".opencode"),
    "codebuddy": (".codebuddy", ".codebuddy"),
    "cline": (".cline", ".cline"),
    "grok": (".grok", ".grok"),
    "zed": (".agents", ".agents"),
    "kimi-code": (".kimi-code", ".kimi-code"),
    "zcode": (".zcode", ".zcode"),
    "trae-global": (".trae", ".trae"),
    "windsurf": (".codeium/windsurf", ".windsurf"),
    "qoderwork": (".qoderwork", None),
    "comate": (".comate", ".comate"),
    "vscode": (".copilot", ".github"),
}
HOSTS = ("all", "skills", "expert", "codex", "codex-expert", "trae", "antigravity", *PORTABLE_HOSTS)

PLUGIN_REL = Path(".codebuddy-plugin") / "plugin.json"

# 运行时产物不是包内容；参与比对会制造假漂移（``.in_use/<pid>`` 由应用写入）。
SKIP_DIRS = frozenset({"__pycache__", ".in_use"})
SKIP_SUFFIXES = frozenset({".pyc", ".pyo"})


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ignored(rel: Path) -> bool:
    """是否属于运行时产物（按相对路径的目录名或后缀判断）。"""
    return bool(set(rel.parts) & SKIP_DIRS) or rel.suffix in SKIP_SUFFIXES


def _is_link(path: Path) -> bool:
    """是否为符号链接或 Windows 目录联接（Junction）。

    Python 3.12+ 才有 ``Path.is_junction``；低版本退化为 ``is_symlink``，
    宁可漏判也不能因版本差异崩掉——漏判由 ``apply`` 的 ``_strip_junctions`` 兜底。
    """
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    return bool(is_junction and is_junction())


def _strip_junctions(dest: Path) -> list[str]:
    """移除 ``dest`` 下的全部链接/联接，返回被移除的相对路径。

    **必须在铺文件之前做**：Junction 是目录级重定向，往里面 ``copy2`` 等于改公共池，
    随后的「删计划外文件」会直接从池里删源文件——一次 ``--apply`` 就能毁掉 SSOT。
    ``os.rmdir`` 对 Junction 只删重定向本身，不碰目标目录内容。
    """
    removed: list[str] = []
    if not dest.is_dir():
        return removed
    links = [(item, rel) for item, rel in _walk(dest) if _is_link(item)]
    for item, rel in sorted(links, key=lambda pair: len(pair[1].parts), reverse=True):
        removed.append(rel.as_posix())
        try:
            os.rmdir(item)  # Junction/目录符号链接：只断链接，不碰目标内容
        except OSError:
            item.unlink(missing_ok=True)  # 文件符号链接
    return removed


def read_plugin(name: str) -> dict:
    """读专家包的 plugin.json；缺失或非法 JSON 时抛 OSError/ValueError 由上层统一报。"""
    return json.loads((EXPERTS_ROOT / name / PLUGIN_REL).read_text(encoding="utf-8-sig"))


def _declared(plugin: dict, key: str) -> list[str]:
    """取 plugin.json 的 ``agents`` / ``skills`` 声明，归一为池内条目名。

    声明形如 ``./agents/xxx.md`` 或 ``./skills/xxx``：**取 basename 去池里找**，
    这正是「元数据声明 + 池供内容」的约定，故包目录内不需要 agents/skills 实体。
    """
    raw = plugin.get(key) or []
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise ValueError(f"plugin.json 的 {key} 必须是字符串数组，实际为 {type(raw).__name__}")
    return [Path(item.replace("\\", "/")).name for item in raw]


def _walk(base: Path) -> list[tuple[Path, Path]]:
    """遍历 ``base``，返回 ``(条目, 相对路径)``；**遇链接/联接即剪枝，不穿透**。

    剪枝不是优化而是正确性要求：落点里若残留指向公共池的 Junction，``rglob`` 会穿进去把
    池内文件当成「落点已有文件」，于是「内容相同」被误判为一致，漂移永远检不出来。
    """
    if not base.is_dir():
        return []
    out: list[tuple[Path, Path]] = []
    stack = [base]
    while stack:
        current = stack.pop()
        for item in current.iterdir():
            rel = item.relative_to(base)
            if _ignored(rel):
                continue
            if _is_link(item):
                out.append((item, rel))  # 只记录链接本身，不进去
            elif item.is_dir():
                stack.append(item)
            else:
                out.append((item, rel))
    return out


def _dir_files(base: Path) -> dict[str, Path]:
    """递归收集目录下所有非运行时**实体文件**，键为相对 ``base`` 的 posix 路径。"""
    return {rel.as_posix(): item for item, rel in _walk(base) if item.is_file() and not _is_link(item)}


def _check_team(name: str, plugin: dict, root: Path) -> None:
    """team 型专家包的额外硬约束，任一不满足即抛异常（合成期失败优于装不上）。

    客户端会在专家中心启用/刷新时清掉 ``settings.json``（已两次复现），缺了它就报
    ``Team type must have settings.json``；把它放在合成期校验，才不会出现
    「包已铺好但宿主拒绝加载」。``memberAgents`` 与 ``agents`` 声明的交叉核对同理：
    成员没被声明 → 落点里有团队元数据却没有人格文件。
    """
    if str(plugin.get("expertType") or "") != "team":
        return

    agent_name = str(plugin.get("agentName") or "")
    team = plugin.get("teamInfo") or {}
    if str(team.get("leadAgent") or "") != agent_name:
        raise ValueError(
            f"teamInfo.leadAgent={team.get('leadAgent')!r} 与 agentName={agent_name!r} 不一致（experts/{name}）"
        )

    declared = set(_declared(plugin, "agents"))
    for member in [agent_name, *(team.get("memberAgents") or [])]:
        if f"{member}.md" not in declared:
            raise ValueError(f"团队角色 {member!r} 未出现在 agents 声明里（experts/{name}）")

    settings = root / "settings.json"
    if not settings.is_file():
        raise FileNotFoundError(
            f"team 型专家包缺 settings.json：experts/{name}/settings.json（应为 {{\"agent\": \"{agent_name}\"}}）"
        )
    try:
        data = json.loads(settings.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise ValueError(f"settings.json 不是合法 JSON（experts/{name}）：{exc}") from exc
    agent = str(data.get("agent") or "")
    if agent != agent_name:
        raise ValueError(
            f"settings.json 的 agent={agent!r} 与 plugin.json 的 agentName={agent_name!r} 不一致（experts/{name}）"
        )


def expert_plan(name: str) -> dict[str, Path]:
    """合成一个专家包的「应有文件」映射：相对路径 → 源文件。

    三段来源：① 包目录内的元数据（plugin.json / avatars / settings.json / README）
    ② 池内 ``agents/<名>.md`` ③ 池内 ``skills/<名>/**``。

    声明了但池里没有，抛 ``FileNotFoundError``——静默跳过会让落点缺人格却「校验通过」。
    """
    root = EXPERTS_ROOT / name
    plugin = read_plugin(name)
    _check_team(name, plugin, root)

    plan: dict[str, Path] = dict(_dir_files(root))

    for agent in _declared(plugin, "agents"):
        src = AGENTS_ROOT / agent
        if not src.is_file():
            raise FileNotFoundError(f"plugin.json 声明的 agent 不在池内：agents/{agent}")
        plan[f"agents/{agent}"] = src
    for skill in _declared(plugin, "skills"):
        src = SKILLS_ROOT / skill
        if not src.is_dir():
            raise FileNotFoundError(f"plugin.json 声明的 skill 不在池内：skills/{skill}")
        for rel, path in _dir_files(src).items():
            plan[f"skills/{skill}/{rel}"] = path

    return plan


def expert_version(name: str) -> str:
    """从 plugin.json 读版本号；读不到返回空串（cache 目录名依赖它）。"""
    try:
        return str(read_plugin(name).get("version") or "")
    except (OSError, ValueError):
        return ""


def discover() -> list[str]:
    """仓内 ``experts/`` 下每个含 plugin.json 的子目录即一个专家包。"""
    if not EXPERTS_ROOT.is_dir():
        return []
    return [
        child.name
        for child in sorted(EXPERTS_ROOT.iterdir(), key=lambda p: p.name)
        if child.is_dir() and (child / PLUGIN_REL).is_file()
    ]


def diff(plan: dict[str, Path], dest: Path) -> list[str]:
    """比对计划与落点，返回差异描述（空列表 = 一致）。"""
    problems: list[str] = []
    if not dest.is_dir():
        return [f"落点不存在 {dest}"] if plan else []

    entries = _walk(dest)
    for item, rel in sorted(entries, key=lambda pair: pair[1].as_posix()):
        if _is_link(item):
            problems.append(f"残留链接 {rel.as_posix()}（会写穿 SSOT，须 --apply 重挂）")

    existing = {rel.as_posix() for item, rel in entries if item.is_file() and not _is_link(item)}
    for rel, src in sorted(plan.items()):
        target = dest / rel
        if not target.is_file():
            problems.append(f"缺失 {rel}")
        elif sha256(target) != sha256(src):
            problems.append(f"内容不同 {rel}")
    for rel in sorted(existing - set(plan)):
        problems.append(f"多余 {rel}")
    return problems


def apply(plan: dict[str, Path], dest: Path) -> tuple[int, list[str]]:
    """把计划写入落点，删掉计划外文件；返回 (写入文件数, 被剥离的链接)。

    不做「先 rmtree 再铺」：cache 目录里有应用运行时写的 ``.in_use``，
    整目录删除会把正在使用的会话踢掉。
    """
    stripped = _strip_junctions(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for rel in sorted(_dir_files(dest)):
        if rel not in plan:
            (dest / rel).unlink()
    for rel, src in sorted(plan.items()):
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    return len(plan), stripped


def targets(names: list[str]) -> list[tuple[str, Path, dict[str, Path]]]:
    """组装 (标签, 落点, 计划) 三元组：marketplaces 与 cache 两处都要写，
    应用实际加载的是 cache 副本（已实测：只写 marketplaces 不生效）。"""
    out: list[tuple[str, Path, dict[str, Path]]] = []
    for name in names:
        plan = expert_plan(name)
        version = expert_version(name)
        out.append((f"workbuddy-market/{name}", WB_MARKET / name, plan))
        if version:
            out.append((f"workbuddy-cache/{name}@{version}", WB_CACHE / name / version, plan))
    return out


def vscode_skill_targets() -> list[tuple[str, Path, dict[str, Path]]]:
    """为 VS Code Copilot 安装公共 skills 池中的所有独立技能包。"""
    out: list[tuple[str, Path, dict[str, Path]]] = []
    for skill_dir in sorted(SKILLS_ROOT.iterdir(), key=lambda path: path.name):
        if not skill_dir.is_dir():
            continue
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.is_file():
            continue
        plan: dict[str, Path] = {}
        for item, rel in _walk(skill_dir):
            if item.is_file() and not _is_link(item):
                plan[rel.as_posix()] = item
        out.append((f"vscode/{skill_dir.name}", VSCODE_SKILLS / skill_dir.name, plan))
    return out


def workbuddy_skill_targets() -> list[tuple[str, Path, dict[str, Path]]]:
    out: list[tuple[str, Path, dict[str, Path]]] = []
    for skill_dir in sorted(SKILLS_ROOT.iterdir(), key=lambda path: path.name):
        if not skill_dir.is_dir() or not (skill_dir / "SKILL.md").is_file():
            continue
        plan = {rel.as_posix(): item for item, rel in _walk(skill_dir) if item.is_file() and not _is_link(item)}
        out.append((f"workbuddy-skills/{skill_dir.name}", Path.home() / ".workbuddy" / "skills" / skill_dir.name, plan))
    return out


def host_initialized(host: str) -> bool:
    if host == "vscode":
        root = Path.home() / ".copilot"
        return root.is_dir() or (root / "skills").is_dir()
    if host == "codex" or host == "codex-expert":
        return (Path.home() / ".codex").is_dir()
    if host == "trae":
        root = Path.home() / ".trae-cn"
        return root.is_dir() and any((root / name).is_file() for name in ("argv.json", "plugin-config.json", "installed-plugins.json"))
    if host == "antigravity":
        root = Path.home() / ".gemini"
        return (root / "config" / "plugins").is_dir() or (root / "antigravity").is_dir()
    if host not in PORTABLE_HOSTS:
        return False
    user_dir, _ = PORTABLE_HOSTS[host]
    root = Path.home() / user_dir
    managed = root / "skills"
    return root.is_dir() and (
        any((root / name).is_file() for name in ("argv.json", "settings.json", "config.json", "config.toml", "opencode.json"))
        or managed.is_dir()
    )


def portable_skill_targets(host: str, project: Path | None = None) -> list[tuple[str, Path, dict[str, Path]]]:
    if host not in PORTABLE_HOSTS:
        return []
    user_dir, project_dir = PORTABLE_HOSTS[host]
    root = (project if project is not None else Path.home()) / (project_dir if project is not None and project_dir else user_dir)
    skill_root = root / "skills"
    out: list[tuple[str, Path, dict[str, Path]]] = []
    for skill_dir in sorted(SKILLS_ROOT.iterdir(), key=lambda path: path.name):
        skill_file = skill_dir / "SKILL.md"
        if not skill_dir.is_dir() or not skill_file.is_file():
            continue
        plan = {rel.as_posix(): item for item, rel in _walk(skill_dir) if item.is_file() and not _is_link(item)}
        out.append((f"{host}/{skill_dir.name}", skill_root / skill_dir.name, plan))
    return out


def special_skill_targets(host: str) -> list[tuple[str, Path, dict[str, Path]]]:
    roots = {
        "codex": Path.home() / ".codex" / "skills",
        "codex-expert": Path.home() / ".codex" / "skills",
        "trae": Path.home() / ".trae-cn" / "skills",
        "antigravity": Path.home() / ".gemini" / "config" / "plugins",
    }
    if host not in roots:
        return []
    out = []
    for skill_dir in sorted(SKILLS_ROOT.iterdir(), key=lambda path: path.name):
        if not skill_dir.is_dir() or not (skill_dir / "SKILL.md").is_file():
            continue
        plan = {rel.as_posix(): item for item, rel in _walk(skill_dir) if item.is_file() and not _is_link(item)}
        out.append((f"{host}/{skill_dir.name}", roots[host] / skill_dir.name, plan))
    return out


def main(argv: list[str] | None = None) -> int:
    help_aliases = {"?", "-?", "--?", "/?", "-h", "--h", "/h", "h",
                    "help", "-help", "--help", "/help"}
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if len(raw_argv) == 1 and raw_argv[0].lower() in help_aliases:
        argv = ["--help"]
    else:
        argv = ["--help" if item.lower() in help_aliases else item for item in raw_argv]
    parser = argparse.ArgumentParser(description="合成并挂载专家包到 WorkBuddy，或只检漂移")
    parser.add_argument("--check", action="store_true", help="只比对不落盘（默认行为）")
    parser.add_argument("--apply", action="store_true", help="写入落点")
    parser.add_argument(
        "--host",
        choices=HOSTS,
        default="all",
        help="选择宿主；默认 all，与 cw-alm 同一平台表",
    )
    parser.add_argument("--project", type=Path, help="为项目范围宿主指定现有项目目录")
    parser.add_argument("--expert", action="append", metavar="NAME", help="只处理指定专家包（可重复）")
    parser.add_argument("--export", metavar="DIR", help="只把完整包合成到 DIR，不碰宿主")
    parser.add_argument(
        "--check-source",
        action="store_true",
        help="只校验池 + 元数据能合成完整包（不依赖宿主落点，CI 用）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON（CI 解析用）")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # --help → 0；用法错 → argparse 抛 2，统一转 64
        return EXIT_OK if not exc.code else EXIT_USAGE

    if not AGENTS_ROOT.is_dir() or not SKILLS_ROOT.is_dir():
        print(f"失败：公共池缺失（{AGENTS_ROOT} 或 {SKILLS_ROOT}）", file=sys.stderr)
        return EXIT_VIOLATION

    names = args.expert or discover()
    if not names:
        print(f"失败：{EXPERTS_ROOT} 下没有含 {PLUGIN_REL} 的专家包", file=sys.stderr)
        return EXIT_VIOLATION

    try:
        plans = {name: expert_plan(name) for name in names}
    except (OSError, ValueError, FileNotFoundError) as exc:
        print(f"失败：{exc}", file=sys.stderr)
        return EXIT_VIOLATION

    if args.check_source:
        # expert_plan 已经核对元数据自洽与池内文件存在；能走到这里即源合法。
        # CI 上没有 ~/.workbuddy 落点，--check 会全报缺失，故单列此模式避免假红。
        for name, plan in plans.items():
            print(f"SOURCE OK {name:<44} files={len(plan)}")
        return EXIT_OK

    if args.export:
        out_root = Path(args.export)
        for name in names:
            written, stripped = apply(plans[name], out_root / name)
            print(f"EXPORT {name:<44} files={written}")
            for rel in stripped:
                print(f"       已剥离链接 {rel}", file=sys.stderr)
        return EXIT_OK

    results = []
    drifted = 0
    mount_targets = []
    if args.host in ("expert", "all"):
        mount_targets.extend(targets(names))
    if args.host in ("skills", "all"):
        mount_targets.extend(workbuddy_skill_targets())
    if args.host == "vscode":
        mount_targets.extend(vscode_skill_targets())
    elif args.host in PORTABLE_HOSTS:
        project = args.project.resolve() if args.project is not None else None
        if project is not None and not project.is_dir():
            print(f"失败：项目目录不存在 {project}", file=sys.stderr)
            return EXIT_USAGE
        mount_targets.extend(portable_skill_targets(args.host, project))
    elif args.host in ("codex", "codex-expert", "trae", "antigravity"):
        mount_targets.extend(special_skill_targets(args.host))
    elif args.host == "all":
        mount_targets.extend(vscode_skill_targets())
        for host in PORTABLE_HOSTS:
            if host != "vscode" and host_initialized(host):
                mount_targets.extend(portable_skill_targets(host))
        for host in ("codex", "codex-expert", "trae", "antigravity"):
            if host_initialized(host):
                mount_targets.extend(special_skill_targets(host))
    for label, dest, plan in mount_targets:
        problems = diff(plan, dest)
        drifted += bool(problems)
        results.append(
            {"target": label, "path": str(dest), "files": len(plan), "ok": not problems, "problems": problems}
        )
        if args.apply:
            if _is_link(dest):
                # 映射落点（Junction 指向公共池）：copy2 穿透后是「拷贝给同一文件」
                # 必报 WinError 32，且删除/清理会穿透 SSOT；内容天然同步，整体跳过。
                print(f"SKIP  {label:<44} files={len(plan)}（映射落点，不拷不删）")
                continue
            written, stripped = apply(plan, dest)
            print(f"APPLY {label:<44} files={written}")
            for rel in stripped:
                print(f"       已剥离链接 {rel}（防写穿 SSOT）", file=sys.stderr)

    if args.json:
        print(json.dumps({"ok": not drifted, "targets": results}, ensure_ascii=False, indent=2))
    elif not args.apply:
        for r in results:
            print(f"{'OK   ' if r['ok'] else 'DRIFT'} {r['target']:<44} files={r['files']}")
        for r in results:
            for p in r["problems"]:
                print(f"       - {r['target']}: {p}", file=sys.stderr)

    if args.apply:
        print(f"\n挂载完成：{len(results)} 个落点 → {WB_HOME}")
        print("重启宿主会话后生效（技能列表按目录签名缓存，会自动重建）。")
        return EXIT_OK

    if drifted:
        print(f"\n{drifted} 个落点与仓库不一致；跑 --apply 同步。", file=sys.stderr)
        return EXIT_VIOLATION
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
