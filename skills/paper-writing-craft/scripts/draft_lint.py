#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
draft_lint.py — 论文稿件交稿自清门禁（零依赖）

用法:
    python draft_lint.py <稿件.md> [--type thesis|master|phd|course|journal] [--json]

退出码:
    0 = 通过，可送核查
    2 = 存在致命项，禁止送核查
    1 = 用法/IO 错误

设计原则:
    只做"写作侧"能自查的事（占位符、锚点缺失、结构缺口、编号连续性）。
    事实真伪、引用是否真实存在、抄袭与AI痕迹 —— 一律不归本脚本管，
    交给核查侧专家维真（paper-integrity-auditor）。
"""

import argparse
import json
import os
import re
import sys

FATAL = "致命"
MAJOR = "严重"
MINOR = "提示"

# 未完成占位符（致命）
PLACEHOLDER_FATAL = [
    r"\[TODO\]", r"TODO", r"XXX+", r"\?\?\?", r"占位符",
    r"【待填[^】]*】", r"\[引用\]", r"\[此处[^]]*\]", r"<[^>\s]*待[^>\s]*>",
]

# 待补字段（严重：允许存在但必须销账或列入送核查清单）
PLACEHOLDER_MAJOR = [
    r"待补", r"待填", r"字段待补", r"DOI\s*[:：]\s*$",
]

# 无锚点的模糊断言（严重）
VAGUE_ASSERTIONS = [
    r"研究表明", r"研究显示", r"研究证实", r"据统计", r"众所周知",
    r"大量研究", r"实践证明", r"相关数据显示", r"有学者指出", r"专家认为",
]

# 过度绝对化表述（提示）
ABSOLUTE_TERMS = [
    r"所有[^，。；]{0,6}都", r"全部[^，。；]{0,6}均", r"必然", r"一定能",
    r"毫无疑问", r"彻底解决", r"完全证明",
]

REQUIRED_SECTIONS = {
    "course":  ["引言", "结论"],
    "thesis":  ["摘要", "绪论", "文献综述", "结论", "参考文献"],
    "master":  ["摘要", "绪论", "文献综述", "研究设计", "结论", "参考文献"],
    "phd":     ["摘要", "绪论", "文献综述", "研究设计", "讨论", "结论", "参考文献"],
    "journal": ["摘要", "引言", "结论", "参考文献"],
}

# 章节关键词命中任一即可（用「或」而非「与」，避免不同学科叫法差异误报）
SECTION_ALIASES = {
    "摘要": ["摘要", "内容提要", "abstract"],
    "绪论": ["绪论", "引言", "前言", "问题的提出", "introduction"],
    "文献综述": ["文献综述", "研究综述", "文献回顾", "国内外研究", "研究现状", "literature review"],
    "研究设计": ["研究设计", "研究方法", "研究方案", "理论框架", "研究假设", "method", "methodology"],
    "讨论": ["讨论", "结果与分析", "分析与讨论", "discussion"],
    "结论": ["结论", "结语", "总结与展望", "结论与展望", "conclusion"],
    "参考文献": ["参考文献", "参考书目", "references", "bibliography"],
}

RE_SENT_SPLIT = re.compile(r"[。！？；\n]")
RE_RID = re.compile(r"\bR-\d{2,3}\b")
RE_EID = re.compile(r"\bE-\d{2,3}\b")
RE_HEAD = re.compile(r"^\s{0,3}#{1,6}\s*(.+?)\s*$")


def read_text(path):
    if not os.path.isfile(path):
        raise IOError("文件不存在: %s" % path)
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def split_sentences(text):
    parts = RE_SENT_SPLIT.split(text)
    return [p.strip() for p in parts if p.strip()]


def check_placeholders(text, issues):
    for lineno, line in enumerate(text.splitlines(), 1):
        for pat in PLACEHOLDER_FATAL:
            if re.search(pat, line):
                issues.append({
                    "level": FATAL, "code": "PH-01", "line": lineno,
                    "msg": "残留未完成占位符，禁止送核查",
                    "excerpt": line.strip()[:80],
                    "fix": "补齐内容或删除该段；若为暂缺材料，改用送核查清单登记",
                })
                break
        else:
            for pat in PLACEHOLDER_MAJOR:
                if re.search(pat, line):
                    issues.append({
                        "level": MAJOR, "code": "PH-02", "line": lineno,
                        "msg": "存在待补字段，须销账或列入送核查清单",
                        "excerpt": line.strip()[:80],
                        "fix": "以检索结果补齐元数据；查不到则列入清单的『高优先核查项』",
                    })
                    break


def check_vague_assertions(text, issues):
    for lineno, line in enumerate(text.splitlines(), 1):
        if not any(re.search(p, line) for p in VAGUE_ASSERTIONS):
            continue
        for sent in split_sentences(line):
            if not any(re.search(p, sent) for p in VAGUE_ASSERTIONS):
                continue
            if RE_RID.search(sent) or RE_EID.search(sent):
                continue
            issues.append({
                "level": MAJOR, "code": "AN-01", "line": lineno,
                "msg": "模糊断言未挂证据锚点（无 R-xx / E-xx）",
                "excerpt": sent[:80],
                "fix": "补 R-xx 引用并挂 E-xx 编号；无法取证则删除该断言",
            })


def check_absolute(text, issues):
    for lineno, line in enumerate(text.splitlines(), 1):
        for pat in ABSOLUTE_TERMS:
            if re.search(pat, line):
                issues.append({
                    "level": MINOR, "code": "AB-01", "line": lineno,
                    "msg": "绝对化表述，建议加限定条件",
                    "excerpt": line.strip()[:80],
                    "fix": "补情境/样本/时间限定，或改用『在……条件下』",
                })
                break


def check_sections(text, ptype, issues):
    heads = []
    for line in text.splitlines():
        m = RE_HEAD.match(line)
        if m:
            heads.append(m.group(1))
    head_blob = " | ".join(heads).lower()
    for sec in REQUIRED_SECTIONS.get(ptype, REQUIRED_SECTIONS["thesis"]):
        aliases = SECTION_ALIASES.get(sec, [sec])
        if not any(a.lower() in head_blob for a in aliases):
            issues.append({
                "level": MAJOR, "code": "ST-01", "line": 0,
                "msg": "章节结构缺口：缺少『%s』或其等价标题" % sec,
                "excerpt": "已识别标题：%s" % (" / ".join(heads[:12]) or "无"),
                "fix": "补该章节，或说明本学科范式下的等价章节名称",
            })


def check_refs(text, issues):
    defined = {}
    for lineno, line in enumerate(text.splitlines(), 1):
        for rid in RE_RID.findall(line):
            defined.setdefault(rid, {"def_line": lineno, "cited": 0, "def_context": line.strip()[:60]})
            # 定义行特征：R-xx 出现在行首附近，或处于表格首列
            is_def = bool(re.match(r"^\s*\|?\s*%s\s*[|：:]" % re.escape(rid), line))
            if is_def:
                defined[rid]["is_def"] = True
            elif not line.strip().startswith("|") or line.count("|") < 2:
                defined[rid]["cited"] += 1

    nums = sorted(int(r.split("-")[1]) for r in defined if re.match(r"^R-\d+$", r))
    if nums:
        missing = [n for n in range(1, nums[-1] + 1) if n not in nums]
        if missing:
            issues.append({
                "level": MAJOR, "code": "RF-01", "line": 0,
                "msg": "R 编号不连续，缺号：%s" % ", ".join("R-%02d" % n for n in missing[:20]),
                "excerpt": "已定义 %d 条，最大编号 R-%02d" % (len(nums), nums[-1]),
                "fix": "补上缺失条目或重排编号，保证全篇连续",
            })

    uncited = [r for r, v in defined.items() if v.get("is_def") and v["cited"] == 0]
    if uncited:
        issues.append({
            "level": MINOR, "code": "RF-02", "line": 0,
            "msg": "存在疑似未被正文引用的条目 %d 条" % len(uncited),
            "excerpt": ", ".join(sorted(uncited)[:15]),
            "fix": "在正文对应论断处引用，或从参考文献表移除",
        })
    return len(nums)


def run(path, ptype):
    text = read_text(path)
    issues = []
    check_placeholders(text, issues)
    check_vague_assertions(text, issues)
    check_absolute(text, issues)
    check_sections(text, ptype, issues)
    n_refs = check_refs(text, issues)

    order = {FATAL: 0, MAJOR: 1, MINOR: 2}
    issues.sort(key=lambda x: (order[x["level"]], x["line"]))
    counts = {FATAL: 0, MAJOR: 0, MINOR: 0}
    for it in issues:
        counts[it["level"]] += 1
    return {
        "file": path,
        "type": ptype,
        "chars": len(text),
        "ref_count": n_refs,
        "counts": counts,
        "issues": issues,
        "exit": 2 if counts[FATAL] else 0,
    }


def main():
    ap = argparse.ArgumentParser(description="论文稿件交稿自清门禁")
    ap.add_argument("path", help="稿件 Markdown 文件路径")
    ap.add_argument("--type", default="thesis",
                    choices=["thesis", "master", "phd", "course", "journal"],
                    help="论文类型，默认 thesis")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    try:
        res = run(args.path, args.type)
    except IOError as e:
        sys.stderr.write("ERROR: %s\n" % e)
        return 1

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return res["exit"]

    print("=" * 62)
    print("稿件自清报告  %s" % os.path.basename(res["file"]))
    print("类型 %s ｜ 字数 %d ｜ 引用条目 %d" % (res["type"], res["chars"], res["ref_count"]))
    print("致命 %d ｜ 严重 %d ｜ 提示 %d" % (res["counts"][FATAL], res["counts"][MAJOR], res["counts"][MINOR]))
    print("=" * 62)
    if not res["issues"]:
        print("✅ 无问题，可送核查。")
    for it in res["issues"]:
        loc = ("L%d" % it["line"]) if it["line"] else "全局"
        print("[%s][%s] %s %s" % (it["level"], it["code"], loc, it["msg"]))
        print("    原文: %s" % it["excerpt"])
        print("    处置: %s" % it["fix"])
    print("-" * 62)
    if res["exit"] == 2:
        print("❌ 存在致命项，禁止送核查 —— 先销账再交给维真。")
    else:
        print("✅ 可送核查：生成送核查清单后交给维真做全检。")
    return res["exit"]


if __name__ == "__main__":
    sys.exit(main())
