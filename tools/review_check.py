#!/usr/bin/env python3
"""审稿报告结构校验器 —— 模拟审稿技能的交付约束脚本

用法:
    python review_check.py <审稿报告.md>

无第三方依赖。机器可判定的检查:
- 六大节齐全且有序(Review setup / R1 / R2 / R3 / 跨审综合 / 风险)
- 三份审稿人报告骨架一致(七小节)
- 互盲违规语(单份报告内出现"如审稿人/同意另一位/审稿人们共同")
- concern 表字段(主张指针/证据指针/解约条件)齐全——Major 表必须四列以上
- 12轴适用性总览存在且行数=12
- 串行模拟时必须声明"互盲无法保证"

退出码: 0=通过或仅警告, 1=阻断
每项断言输出匹配数(0≠通过——先看校验器是否真的跑到了)。
"""
import re
import sys

BLOCKERS, WARNS, OKS = [], [], []


def check(path):
    text = open(path, encoding="utf-8").read()

    if len(text) < 120:
        print("🔴 探针失败: 文件过短，可能读错文件（纯格式审报告天然较短，阈值 120 字符）")
        return 1
    OKS.append(f"文件读取（{len(text)} 字符）")

    # 0. 模块识别：Review setup 里的模块声明决定校验哪些节
    #    全跑(F+R1-R3)=七节全校验；只格式(F)=Review setup+格式审查；
    #    只技术(R1-R3)=无格式审查节；部分技术审=按实际审稿人数
    # ⚠️ 实测坑：声明行常带后续说明文字（"——技术审稿人 R1-R3 未启动..."），
    #    其中 R1/技术 字样会误触发 has_tech——只取声明的判定短语（首个 —— 或 ； 前）
    m_mod = re.search(r"\*\*审稿模块\*\*[：:]\s*([^—;\n；]+)", text)
    mode = m_mod.group(1).strip() if m_mod else "全跑（F + R1-R3）"  # 未声明按全跑(向后兼容旧报告)
    has_format = "格式" in mode
    has_tech = ("R1" in mode or "技术" in mode or "全跑" in mode) and "只格式" not in mode
    n_reviewers = len(re.findall(r"^## 审稿人 \d", text, re.M))

    # 1. 节结构按模块适配
    must = ["Review setup"]
    if has_tech:
        for i in range(1, n_reviewers + 1):
            must.append(f"审稿人 {i}")
        if n_reviewers >= 2:
            must.append("跨审综合")
    if has_format:
        must.append("格式审查")
    if has_tech:
        must.append("风险与无支撑主张")
    pos = []
    for s in must:
        p = text.find(f"## {s}")
        if p < 0:
            BLOCKERS.append(f"缺大节: {s}")
            pos.append(-1)
        else:
            pos.append(p)
    if -1 not in pos and pos != sorted(pos):
        BLOCKERS.append("大节顺序错乱")
    elif -1 not in pos:
        OKS.append(f"节结构齐全且有序（模块：{mode}）")

    # 1b. 格式审查节含汇总统计
    fmt_seg = re.search(r"## 格式审查(.*?)(?=\n## )", text, re.S)
    if fmt_seg:
        if "汇总统计" not in fmt_seg.group(1):
            WARNS.append("格式审查节缺汇总统计行")
        elif "必改" not in fmt_seg.group(1):
            WARNS.append("格式审查节缺「必改」标记列")
        else:
            OKS.append("格式审查汇总与必改标记齐全")

    # 2. 审稿人报告骨架一致性(七小节)
    skeleton = ["总体评估", "谁会关心", "主要优点", "Major Concerns", "Minor Comments", "五轴评估", "建议姿态"]
    r1_start = text.find("## 审稿人 1"); r2_start = text.find("## 审稿人 2")
    r3_start = text.find("## 审稿人 3"); synth = text.find("## 跨审综合")
    for name, s, e in [("R1", r1_start, r2_start), ("R2", r2_start, r3_start), ("R3", r3_start, synth)]:
        if s < 0 or e < 0:
            continue  # 缺节已在上面报
        seg = text[s:e]
        missing = [k for k in skeleton if k not in seg]
        if missing:
            BLOCKERS.append(f"{name} 骨架缺小节: {missing}")
    if not any(f"骨架缺小节" in b for b in BLOCKERS):
        OKS.append("三审稿人骨架一致（七小节）")

    # 3. 互盲违规语(只在单份报告区间内查——跨审综合里"共识/提出者"是合法的)
    viol = []
    for name, s, e in [("R1", r1_start, r2_start), ("R2", r2_start, r3_start), ("R3", r3_start, synth)]:
        if s < 0 or e < 0:
            continue
        seg = text[s:e]
        for pat in [r"如审稿人\s*[123]", r"同意另[一位名]", r"审稿人们共同", r"另一位审稿人", r"其他审稿人"]:
            for m in re.finditer(pat, seg):
                viol.append(f"{name}: 「{m.group(0)}」")
    if viol:
        for v in viol:
            BLOCKERS.append(f"互盲违规语 {v}")
    else:
        OKS.append("无互盲违规语")

    # 4. concern 表字段——Major 表至少含 主张指针/证据指针/意见/解约条件
    major_tables = re.findall(r"### Major Concerns\s*\n+(.*?)(?=\n### |\n## )", text, re.S)
    for i, tbl in enumerate(major_tables):
        if "无 Major" in tbl:
            continue
        header = re.search(r"\|(.+)\|", tbl)
        if not header:
            BLOCKERS.append(f"审稿人{i+1} Major 表缺表头")
            continue
        cols = header.group(1)
        for need in ["主张", "证据", "意见", "解约"]:
            if need not in cols:
                BLOCKERS.append(f"审稿人{i+1} Major 表缺列: {need}")
    if not any("Major 表缺" in b for b in BLOCKERS) and major_tables:
        OKS.append(f"Major 表字段齐全（{len(major_tables)} 份）")

    # 5. 12 轴适用性总览（只数"适用性总览"小节之后的表——跨审综合节还有共识/分歧表,
    #    区间抓取曾把整个跨审综合的所有表都数了造成误报, 实测教训）
    m = re.search(r"## 跨审综合(.*?)(?=\n## )", text, re.S)
    if m:
        seg = m.group(1)
        if "适用性总览" not in seg:
            WARNS.append("跨审综合缺「12轴适用性总览」")
        else:
            tail = seg.split("适用性总览", 1)[1]  # 只取总览小节之后的内容
            data_rows = [l for l in tail.split("\n")
                         if l.startswith("|") and not re.match(r"^\|[\s\-|:]+\|$", l)]
            n_data = len([l for l in data_rows if "状态" not in l and "轴" not in l.split("|")[1]])
            if n_data != 12:
                BLOCKERS.append(f"12轴总览数据行数 {n_data} ≠ 12")
            else:
                OKS.append("12 轴适用性总览齐全")

    # 6. 互盲执行声明 + 用户附加标准字段
    if "串行模拟" in text and "互盲无法保证" not in text and "独立性存疑" not in text:
        BLOCKERS.append("声明了串行模拟但未声明「互盲无法保证」")
    elif "互盲执行" in text:
        OKS.append("互盲执行方式已声明")
    if "用户附加标准" not in text:
        WARNS.append("Review setup 缺「用户附加标准」字段（预审确认环节的落档）")
    else:
        OKS.append("用户附加标准字段已声明")

    # 7. 占位符残留(排除数学环境)
    no_math = re.sub(r"\$[^$\n]+\$", "", text)
    bad_ph = [p for p in re.findall(r"\{[^}\n]{1,50}\}", no_math)
              if any(k in p for k in ["…", "占位", "PAPER", "YYYY"])]
    if bad_ph:
        BLOCKERS.append(f"模板占位符残留 {len(bad_ph)} 处: {bad_ph[:3]}")
    elif "{稿件短标题}" in text:
        BLOCKERS.append("标题占位符未替换")

    print(f"=== 审稿报告校验: {path} ===")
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
        print("用法: python review_check.py <审稿报告.md>")
        print("校验范围按报告 Review setup 的「审稿模块」声明自动适配（全跑/只格式审/只技术审）")
        sys.exit(2 if len(sys.argv) != 2 else 0)  # 无参数=用法错误(2), --help=正常(0)
    sys.exit(check(sys.argv[1]))
