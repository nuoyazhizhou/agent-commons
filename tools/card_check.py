#!/usr/bin/env python3
"""精读卡片结构校验器 —— 论文分层阅读技能的交付约束脚本

用法:
    python card_check.py <卡片.md> [--max-page N] [--tier 速读卡|主线卡|深读卡]

退出码: 0=通过, 1=有阻断项
每项断言都输出匹配数（计数为 0 ≠ 通过，先看是产物缺陷还是校验器没跑到）。
"""
import argparse
import os
import re
import sys


def check(card_path, tier=None, max_page=None):
    text = open(card_path, encoding="utf-8").read()
    card_dir = os.path.dirname(os.path.abspath(card_path))
    blockers, warns, passes = [], [], []

    def ok(name, detail=""):
        passes.append(f"{name}" + (f"（{detail}）" if detail else ""))

    # ---- 0. 探针: 确认文件真的读到了 ----
    if len(text) < 200:
        print("🔴 探针失败: 文件过短，可能读错文件")
        return 1
    ok("文件读取", f"{len(text)} 字符")

    # ---- 1. 头部状态块 ----
    for field in ["卡片档位", "来源覆盖", "提取置信", "锚定档位"]:
        if f"**{field}**" not in text:
            blockers.append(f"头部缺字段: {field}")
    m = re.search(r"\*\*卡片档位\*\*：\s*(速读卡|主线卡|深读卡)", text)
    declared = m.group(1) if m else None
    if declared:
        ok("档位声明", declared)
        if tier and declared != tier:
            blockers.append(f"档位不符: 头部声明 {declared}，期望 {tier}")
    else:
        blockers.append("卡片档位缺失或值非法（速读卡/主线卡/深读卡）")

    # 摘要锚禁令: 来源覆盖=仅摘要/仅元数据 时，档位必须是速读卡
    if re.search(r"\*\*来源覆盖\*\*：.*(仅摘要|仅元数据)", text) and declared != "速读卡":
        blockers.append("摘要锚违规: 仅摘要来源却不是速读卡（封顶规则）")

    # ---- 2. 节编号连续（按档位要求） ----
    secs = re.findall(r"^## (\d{2}) ", text, re.M)
    nums = [int(s) for s in secs]
    expect = {"速读卡": [1, 2, 3], "主线卡": list(range(1, 9)), "深读卡": list(range(1, 17))}
    exp = expect.get(declared or "", None)
    if exp is None:
        warns.append(f"未知档位 {declared}，跳过节号核对")
    else:
        if nums != exp:
            blockers.append(f"节编号断档/多余: 实际 {nums}，{declared}应为连续 {exp}")
        else:
            ok("节编号连续", f"{len(nums)} 节")
    if re.search(r"^## (17|18)\b", text, re.M):
        blockers.append("出现第 17/18 节（禁止）")

    # ---- 3. 档位必备节内容 ----
    if declared == "速读卡":
        if "行动建议" not in text:
            blockers.append("速读卡缺行动建议")
        if "【推断】" not in text.split("行动建议")[0].replace("行动建议【推断】", "") and "行动建议【推断】" not in text:
            blockers.append("行动建议未标【推断】")
    if declared in ("主线卡", "深读卡"):
        for name in ["核心思路", "方法总览", "证据链", "撑不起的更强结论"]:
            if name not in text:
                blockers.append(f"{declared}缺必备内容: {name}")
        if not re.search(r"\*\*主透镜\*\*：\s*\S+", text) or "**主透镜**：{速读卡留空" in text or "方法型" not in text and "发现型" not in text and "资源型" not in text and "临床型" not in text and "材料型" not in text and "综述型" not in text:
            blockers.append("主线卡起必须声明具体透镜")
    if declared == "深读卡":
        for name in ["作者自认的局限", "批判性分析", "研究想法", "新颖性状态", "失败模式"]:
            if name not in text:
                blockers.append(f"深读卡缺必备内容: {name}")
        # 想法六门字段
        s16 = text.split("研究想法")[-1] if "研究想法" in text else ""
        for f in ["核心假设", "与本文的增量", "验证方案"]:
            if s16.count(f) < 1:
                blockers.append(f"第16节想法缺字段: {f}")

    # ---- 4. 占位符残留 ----
    # 先剥掉数学环境($$..$$ 和 $..$)与反引号代码段再找花括号——\frac{a}{b}、
    # 参数集 {1,4,16,32}、引用的 LaTeX 源码说明都不是占位符（实测误报过）
    no_math = re.sub(r"\$\$.*?\$\$", "", text, flags=re.S)
    no_math = re.sub(r"\$[^$\n]+\$", "", no_math)
    no_math = re.sub(r"`[^`\n]+`", "", no_math)
    ph = re.findall(r"\{[^}\n]{1,40}\}", no_math)
    bad_ph = [p for p in ph if any(k in p for k in ["…", "占位", "PAPER", "DATE", "YYYY", "LaTeX"])]
    if bad_ph:
        blockers.append(f"模板占位符残留 {len(bad_ph)} 处: {bad_ph[:3]}")
    elif ph:
        warns.append(f"数学环境外有 {len(ph)} 处花括号内容（人工确认为真实内容而非占位符）")

    # ---- 5. 图片引用双向对齐（markdown ![]() 与 HTML <img src> 都认） ----
    refs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)
    refs += re.findall(r'<img\s[^>]*src="([^"]+)"', text)
    missing = [r for r in refs if not os.path.exists(os.path.join(card_dir, r))]
    if missing:
        blockers.append(f"图片引用指向不存在的文件: {missing}")
    elif refs:
        ok("图片引用", f"{len(refs)} 张全部存在")
        # 磁盘有但没引用
        if os.path.isdir(os.path.join(card_dir, "assets")):
            on_disk = {f for f in os.listdir(os.path.join(card_dir, "assets")) if f.endswith((".png", ".jpg"))}
            referenced = {os.path.basename(r) for r in refs}
            orphan = on_disk - referenced
            if orphan:
                warns.append(f"assets/ 中有 {len(orphan)} 张未被引用: {sorted(orphan)}")
    # 无图时按档位提示
    if not refs:
        if declared == "速读卡":
            ok("速读卡不配图（符合规则）")
        else:
            warns.append("主线/深读卡无配图（纯文本来源可接受，PDF 来源应配图）")

    # ---- 6. 锚点合法性 ----
    pages = [int(p) for p in re.findall(r"PDF第(\d+)页", text)]
    if declared == "速读卡" or True:
        # 有 PDF第N页 锚却声明摘要锚 → 违规
        if re.search(r"\*\*锚定档位\*\*：摘要锚", text) and pages:
            blockers.append("摘要锚下出现页码指针（禁止）")
    if pages and max_page:
        over = [p for p in pages if p > max_page]
        if over:
            blockers.append(f"锚点页码超出论文页数: {over} > {max_page}")
    if pages:
        ok("页锚", f"第{min(pages)}-{max(pages)}页")
    # 指针格式抽检: [论文: 后面必须有内容
    empty_ptr = re.findall(r"\[论文[:：]\s*\]", text)
    if empty_ptr:
        blockers.append(f"空指针 {len(empty_ptr)} 处")

    # ---- 7. 禁用词 ----
    # "新颖性状态"是想法六门的合规字段名，先剥掉再查禁用词（实测误伤过）
    no_field = re.sub(r"新颖性状态[^\n]*", "", text)
    for m in re.finditer(r"新颖|首创|首次|无人探索", no_field):
        ctx = text[max(0, m.start() - 25):m.end() + 25].replace("\n", " ")
        if "作者" in ctx or "自称" in ctx or "论文自述" in ctx or "禁止" in ctx or "除非" in ctx or "无\"" in ctx:
            continue  # 归属作者的引述语境
        blockers.append(f"疑似未归属的新颖性措辞: …{ctx[:60]}…")

    # ---- 8. 三谁分离（深读卡） ----
    if declared == "深读卡":
        try:
            s12 = re.split(r"## 12 ", text)[1].split("## 13")[0]
            if "【推断】" in s12:
                blockers.append("第12节（作者自认局限）混入【推断】内容")
        except IndexError:
            pass

    # ---- 输出 ----
    print(f"=== 精读卡片校验: {os.path.basename(card_path)}（{declared or '未声明档位'}）===")
    for p in passes:
        print(f"  ✅ {p}")
    for w in warns:
        print(f"  🟡 {w}")
    for b in blockers:
        print(f"  🔴 {b}")
    print(f"结论: {'通过' if not blockers else '阻断（修完重跑）'}")
    return 0 if not blockers else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("card")
    ap.add_argument("--tier")
    ap.add_argument("--max-page", type=int)
    a = ap.parse_args()
    sys.exit(check(a.card, a.tier, a.max_page))
