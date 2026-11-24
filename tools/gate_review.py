#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate_review —— 评审修订放行裁决工具

职责：按 pre（修订前授权预检）或 post（修订后检查，默认）评估输入声明。
预检允许为修复未关闭问题而开展授权修改，不能用修订后的检查结果作修订前置条件。

裁决规则（post 阶段；pre 只检查授权与待定条件，FAIL 优先）：
  R1  hard_errors_open 非空                       → 不放行（存在未关闭硬错）
  R2  proposed_changes 存在 authorized != true    → 不放行（超授权改动）
  R3  gates 任一检查 != "pass"                    → 不放行（门禁未全过）
  R4  multi_version_repo 且 two_versions_synced
      != true                                     → 不放行（多版本未同步）
  R5  ledger_triggered_unchecked 非空             → 有条件放行（条件：先核台账承接项）
  R6  verdict_pending_items 非空                  → 有条件放行（条件：待拍板项逐项拍板）
  R7  以上全部未触发                               → 放行
  R0  输入缺必填字段 / 类型非法                    → 报错退出，不用默认值蒙混

输入（JSON，--input 文件或 stdin；pre 仅要求 chapter 和 proposed_changes，其余可提供；post 使用下列必填字段）：
{
  "chapter": "chapter-01",
  "proposed_changes": [                       # 拟落地修改清单（必填，可为空数组）
    {"id": "E-07", "location": "§1.1", "authorized": true}
  ],
  "hard_errors_open": ["E-xx"],               # 未关闭硬错 ID（必填）
  "ledger_triggered_unchecked": ["..."],      # 台账承接/触发项未核（必填）
  "multi_version_repo": true,                 # 是否多版本仓库（必填）
  "two_versions_synced": true,                # 两版同步完成（必填；单版本仓库传 true）
  "gates": {                                  # 门禁四件套（必填，值只允许 pass/fail/not_run）
    "verify_all": "pass", "blocks": "pass",
    "check_public": "pass", "internal": "pass"
  },
  "verdict_pending_items": ["E-25"]           # 待维护者拍板的措辞终稿（可选，默认 []）
}

用法：
    python gate_review.py --input findings.json --phase pre
    python gate_review.py --input findings.json --phase post [--json out.json]
    echo '<json>' | python gate_review.py --input -
    python gate_review.py --example            # 输出示例输入 JSON

依赖：Python 3.8+，仅标准库。
退出码：0 裁决完成（含不放行/有条件放行，属正常裁决结果）；2 输入不合法；3 参数错误。
"""

import argparse
import json
import sys

PASS = "放行"
CONDITIONAL = "有条件放行"
FAIL = "不放行"

REQUIRED_TOP = ["chapter", "proposed_changes", "hard_errors_open",
                "ledger_triggered_unchecked", "multi_version_repo",
                "two_versions_synced", "gates"]
REQUIRED_GATES = ["verify_all", "blocks", "check_public", "internal"]
GATE_VALUES = {"pass", "fail", "not_run"}


def fail_input(msg):
    print(f"[gate_review] 输入不合法：{msg}", file=sys.stderr)
    sys.exit(2)


def load(data, phase='post'):
    if not isinstance(data, dict):
        fail_input("顶层必须是 JSON 对象")
    required = REQUIRED_TOP if phase == 'post' else ['chapter', 'proposed_changes']
    missing = [k for k in required if k not in data]
    if missing:
        fail_input(f"缺少必填字段: {', '.join(missing)}")
    if phase == 'pre':
        for key, value in [('hard_errors_open', []), ('ledger_triggered_unchecked', []),
                           ('multi_version_repo', False), ('two_versions_synced', False), ('gates', {})]:
            data.setdefault(key, value)
    for k in ["hard_errors_open", "ledger_triggered_unchecked"]:
        if not isinstance(data[k], list):
            fail_input(f"{k} 必须是数组")
    if not isinstance(data["proposed_changes"], list):
        fail_input("proposed_changes 必须是数组")
    if not isinstance(data["gates"], dict):
        fail_input("gates 必须是对象")
    gate_missing = [g for g in REQUIRED_GATES if g not in data["gates"]] if phase == 'post' else []
    if gate_missing:
        fail_input(f"gates 缺少: {', '.join(gate_missing)}")
    bad_gates = [f"{g}={v}" for g, v in data["gates"].items()
                 if v not in GATE_VALUES]
    if bad_gates:
        fail_input(f"gates 值非法（只允许 pass/fail/not_run）: {', '.join(bad_gates)}")
    for c in data["proposed_changes"]:
        if not isinstance(c, dict) or "id" not in c or "authorized" not in c:
            fail_input("proposed_changes 每条须含 id 与 authorized 字段")
    data.setdefault("verdict_pending_items", [])
    if not isinstance(data["verdict_pending_items"], list):
        fail_input("verdict_pending_items 必须是数组")
    if not isinstance(data["multi_version_repo"], bool) or \
       not isinstance(data["two_versions_synced"], bool):
        fail_input("multi_version_repo / two_versions_synced 必须是布尔值")
    return data


def adjudicate(d, phase='post'):
    fired, conditions = [], []

    if phase == 'post' and d["hard_errors_open"]:
        fired.append(("R1", FAIL, f"存在未关闭硬错: {', '.join(d['hard_errors_open'])}"))
    unauthorized = [c["id"] for c in d["proposed_changes"] if c["authorized"] is not True]
    if unauthorized:
        fired.append(("R2", FAIL, f"存在超授权改动: {', '.join(unauthorized)}"))
    failed_gates = [f"{g}={v}" for g, v in d["gates"].items() if v != "pass"] if phase == 'post' else []
    if failed_gates:
        fired.append(("R3", FAIL, f"门禁未全过: {', '.join(failed_gates)}"))
    if phase == 'post' and d["multi_version_repo"] and d["two_versions_synced"] is not True:
        fired.append(("R4", FAIL, "多版本仓库但 two_versions_synced != true"))

    if d["ledger_triggered_unchecked"]:
        conditions.append("先核台账承接/触发项: " + ", ".join(d["ledger_triggered_unchecked"]))
        fired.append(("R5", CONDITIONAL, "台账承接项未核"))
    if d["verdict_pending_items"]:
        conditions.append("待拍板项须逐项拍板: " + ", ".join(d["verdict_pending_items"]))
        fired.append(("R6", CONDITIONAL, "存在待维护者拍板项"))

    if any(v == FAIL for _, v, _ in fired):
        verdict = FAIL
    elif conditions:
        verdict = CONDITIONAL
    else:
        verdict = PASS
        fired.append(("R7", PASS, "全部规则未触发"))

    return {
        "chapter": d["chapter"],
        "phase": phase,
        "verdict": verdict,
        "conditions": conditions if verdict in (CONDITIONAL,) else [],
        "rules_fired": [{"rule": r, "level": v, "detail": s} for r, v, s in fired],
        "note": "仅检查输入声明，不核验授权、证据或门禁来源；修订前预检不代表修订后验收。",
    }


def main():
    ap = argparse.ArgumentParser(description="评审修订前预检或修订后检查")
    ap.add_argument("--input", required=False, default="-",
                    help="JSON 文件路径，或 - 表示 stdin")
    ap.add_argument("--json", required=False, help="裁决结果另存 JSON 文件")
    ap.add_argument("--example", action="store_true", help="输出示例输入 JSON 并退出")
    ap.add_argument("--phase", choices=('pre', 'post'), default='post', help="pre=修订前授权预检；post=修订后检查（默认，兼容旧行为）")
    args = ap.parse_args()

    if args.example:
        print(json.dumps({
            "chapter": "chapter-01",
            "proposed_changes": [{"id": "E-07", "location": "§1.1", "authorized": True}],
            "hard_errors_open": [],
            "ledger_triggered_unchecked": [],
            "multi_version_repo": True,
            "two_versions_synced": True,
            "gates": {"verify_all": "pass", "blocks": "pass",
                      "check_public": "pass", "internal": "pass"},
            "verdict_pending_items": [],
        }, ensure_ascii=False, indent=2))
        return

    try:
        if args.input == "-":
            raw = sys.stdin.read()
        else:
            with open(args.input, encoding="utf-8") as f:
                raw = f.read()
        data = json.loads(raw)
    except FileNotFoundError:
        print(f"[gate_review] 文件不存在: {args.input}", file=sys.stderr)
        sys.exit(3)
    except json.JSONDecodeError as e:
        fail_input(f"JSON 解析失败: {e}")

    result = adjudicate(load(data, args.phase), args.phase)
    out = json.dumps(result, ensure_ascii=False, indent=2)
    print(out)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            f.write(out + "\n")

    # 退出码语义：裁决完成即 0（不放行是正常裁决结果，不是工具错误）
    sys.exit(0)


if __name__ == "__main__":
    main()
