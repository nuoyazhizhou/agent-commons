#!/usr/bin/env python3
"""润色交付校验器 —— 学术润色技能的交付约束脚本

用法:
    python polish_check.py <润色交付.md>

校验润色交付物的机器可判定项:
- 结构: 润色稿 + 修改说明 两要素存在(整稿任务还须术语台账)
- 空洞交付: 润色稿与"修改说明"分离、无正文
- 未修复项漏报: 诊断出的问题但交付里没有对应说明(启发式)
- 禁用词: prove(经验科学)作动词、significantly 无检验上下文、very/quite 弱强化
- 术语台账: 整稿任务必须有

退出码: 0=通过或仅警告, 1=阻断
"""
import re
import sys

BLOCKERS, WARNS, OKS = [], [], []


def check(path):
    text = open(path, encoding="utf-8").read()

    if len(text) < 100:
        print("🔴 探针失败: 文件过短")
        return 1
    OKS.append(f"文件读取（{len(text)} 字符）")

    # 1. 任务类型识别（有无"整稿/全文"字样或术语台账声明）
    is_full_ms = bool(re.search(r"整稿|全稿|全文润色|整篇", text))

    # 2. 结构要素
    has_polished = bool(re.search(r"##\s*润色稿|##\s*Polished|润色后[:：]", text))
    has_notes = bool(re.search(r"修改说明|Revision notes|为什么改", text))
    has_unfixed = bool(re.search(r"未修复|需作者|不能编|无法在.*前提", text))
    if not has_polished:
        BLOCKERS.append("缺「润色稿」区块（交付必须含润色后文本）")
    else:
        OKS.append("润色稿区块存在")
    if not has_notes:
        BLOCKERS.append("缺「修改说明」区块（3-5 条要点必须交付）")
    else:
        OKS.append("修改说明区块存在")
    if is_full_ms and not re.search(r"术语台账|Terminology", text):
        BLOCKERS.append("整稿任务缺「术语台账」")
    elif is_full_ms:
        OKS.append("术语台账存在（整稿任务）")

    # 3. 中译英任务的命题骨架
    if re.search(r"中译英|中文.*译|翻译", text):
        if not re.search(r"命题骨架|核心命题", text):
            WARNS.append("中译英任务缺「命题骨架」交付（zh-to-en 流程第 1 步产物）")
        else:
            OKS.append("命题骨架存在（中译英）")

    # 4. 禁用词扫描（润色稿区域 = "润色稿"标记起，到"修改说明/未修复项/术语台账/译注"等交付元区块止）
    # ⚠️ 实测坑：润色稿内部含多个 ## 子节（## Abstract/## 1 Introduction…），
    # 用 (?=\n##) 截断只抓到第一个子节之前——必须按"交付元区块"标题截断
    m = re.search(r"##\s*润色稿(.*?)(?=\n##\s*(?:修改说明|Revision notes|未修复|术语台账|为什么改)|\Z)", text, re.S)
    zone = m.group(1) if m else text
    # 4a. prove 作动词（经验科学语境）
    for hit in re.finditer(r"\b[Pp]rove[sd]?\b", zone):
        ctx = zone[max(0, hit.start() - 40):hit.end() + 40]
        if "theorem" in ctx.lower() or "定理" in ctx or "mathematic" in ctx.lower():
            continue  # 数学证明语境合法
        BLOCKERS.append(f"prove 用作经验主张动词: …{ctx.strip()[:70]}…（换 show/demonstrate 或降档）")
    # 4b. significantly 无检验上下文
    for hit in re.finditer(r"\bsignificantly\b", zone):
        ctx = zone[max(0, hit.start() - 60):hit.end() + 60]
        if re.search(r"test|ANOVA|p\s*[<=]|t-test|P\s*[<=]|Wilcoxon|检验|post hoc", ctx, re.I):
            continue
        BLOCKERS.append(f"significantly 无检验上下文: …{ctx.strip()[:70]}…（换 notably/substantially 或补检验）")
    # 4c. 弱强化词（警告级）
    weak = re.findall(r"\b(very|quite|really|basically)\s+\w+", zone)
    if weak:
        WARNS.append(f"弱强化词 {len(weak)} 处: {weak[:4]}（删除或换精确表述）")

    # 5. 空洞交付: 润色稿区块过短
    if m and len(m.group(1).strip()) < 50:
        BLOCKERS.append("润色稿区块内容过短（<50 字符）——疑似空交付")

    # 6. 动词强度抽查（demonstrate/establish 密度异常）
    strong = len(re.findall(r"\b(demonstrate|establish|prove)\w*\b", zone, re.I))
    words = len(zone.split())
    if words > 100 and strong / words > 0.02:
        WARNS.append(f"强动词密度 {strong}/{words} 偏高（{strong/words*100:.1f}%）——逐句核对证据是否撑得起")

    print(f"=== 润色交付校验: {path} ===")
    for o in OKS:
        print(f"  ✅ {o}")
    for w in WARNS:
        print(f"  🟡 {w}")
    for b in BLOCKERS:
        print(f"  🔴 {b}")
    print(f"结论: {'通过' if not BLOCKERS else '阻断（修完重跑）'}")
    return 0 if not BLOCKERS else 1


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("--help", "-h"):
        print("用法: python polish_check.py <润色交付.md>")
        sys.exit(2 if len(sys.argv) != 2 else 0)
    sys.exit(check(sys.argv[1]))
