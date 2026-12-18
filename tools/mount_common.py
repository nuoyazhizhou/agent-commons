# -*- coding: utf-8 -*-
"""Shared host discovery and skill mounting engine for agent repositories."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_DRIFT = 2
EXIT_USAGE = 64

HERE = Path(__file__).resolve().parent
CANONICAL_HOSTS = HERE.parent / "mount-hosts.json"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def host_profiles() -> dict[str, dict]:
    return load_json(CANONICAL_HOSTS)["hosts"]


def host_root(profile: dict, project: Path | None = None) -> Path:
    env_name = profile.get("config_env")
    if env_name and os.environ.get(env_name):
        base = Path(os.environ[env_name]).expanduser()
    elif project is not None and profile.get("project_dir"):
        base = project
        return base / profile["project_dir"]
    else:
        base = Path.home()
        return base / profile["user_dir"]
    return base


def host_installed(name: str, profile: dict) -> bool:
    root = host_root(profile)
    if name == "vscode":
        return root.is_dir() or (root / "skills").is_dir()
    if name in ("trae", "trae-global"):
        return root.is_dir() and any((root / marker).is_file() for marker in ("argv.json", "plugin-config.json", "installed-plugins.json"))
    if name == "antigravity":
        root = Path.home() / ".gemini"
        return (root / "config" / "plugins").is_dir() or (root / "antigravity").is_dir()
    markers = ("argv.json", "settings.json", "config.json", "config.toml", "opencode.json")
    return root.is_dir() and (
        any((root / marker).is_file() for marker in markers)
        or (root / "skills").is_dir()
        or (root / "agents").is_dir()
    )


def walk_files(root: Path) -> dict[str, Path]:
    if not root.is_dir():
        return {}
    out = {}
    for path in root.rglob("*"):
        if path.is_file() and not any(part in ("__pycache__", ".git") for part in path.relative_to(root).parts):
            out[path.relative_to(root).as_posix()] = path
    return out


def skill_target(name: str, profile: dict, source: Path) -> tuple[Path, dict[str, Path]]:
    root = host_root(profile)
    if name == "vscode":
        dest = root / "skills"
    elif name == "trae-global":
        dest = root / "skills"
    else:
        dest = root / "skills"
    plan = walk_files(source)
    return dest / source.name, plan


def diff(plan: dict[str, Path], dest: Path) -> list[str]:
    problems = []
    existing = walk_files(dest)
    for rel, src in plan.items():
        target = dest / rel
        if not target.is_file():
            problems.append(f"缺失 {target}")
        elif sha256(target) != sha256(src):
            problems.append(f"内容不同 {target}")
    return problems


def apply(plan: dict[str, Path], dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    for rel, src in plan.items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    return len(plan)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="通用 Agent Skills 挂载器")
    parser.add_argument("action", choices=("check", "apply"))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--host", default="all")
    parser.add_argument("--project", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    repo = args.config.resolve().parent
    config = load_json(args.config)
    source_name = config.get("skill_source", "skills")
    skills = config.get("skills", [])
    profiles = host_profiles()
    hosts = list(profiles)

    if args.host != "all":
        if args.host not in profiles:
            print(f"失败：未知宿主 {args.host}", file=sys.stderr)
            return EXIT_USAGE
        hosts = [args.host]

    project = args.project.resolve() if args.project else None
    results = []
    drifted = 0
    for host in hosts:
        profile = profiles[host]
        explicit = args.host != "all"
        installed = host_installed(host, profile)
        if not installed:
            results.append({
                "target": host,
                "path": str(host_root(profile)),
                "ok": True,
                "skipped": True,
                "problems": ["宿主未安装，已跳过"],
            })
            continue
        for skill in skills:
            source = repo / source_name / skill
            if not (source / "SKILL.md").is_file():
                print(f"失败：技能源缺失 {source}", file=sys.stderr)
                return EXIT_DRIFT
            dest, plan = skill_target(host, profile, source)
            problems = diff(plan, dest)
            drifted += bool(problems)
            results.append({"target": f"{host}/{skill}", "path": str(dest), "ok": not problems, "problems": problems})
            if args.action == "apply" and problems:
                written = apply(plan, dest)
                print(f"APPLY {host}/{skill:<24} files={written}")

    if args.json:
        print(json.dumps({"ok": drifted == 0, "targets": results}, ensure_ascii=False, indent=2))
    else:
        for item in results:
            print(f"{'OK   ' if item['ok'] else 'DRIFT'} {item['target']}")
            for problem in item["problems"]:
                print(f"       - {problem}", file=sys.stderr)

    if args.action == "check" and drifted:
        return EXIT_DRIFT
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
