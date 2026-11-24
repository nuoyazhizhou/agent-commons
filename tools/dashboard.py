#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agent Commons: 评审台账解析与静态快照看板 (Ledger & Dashboard Engine)
零外部依赖，纯 Python 3.8+ 标准库实现。
支持 Markdown 控制台概览、JSON 导出、以及高度可视化的单文件交互式 HTML 看板。
"""

import sys
import os
import re
import json
import html
import argparse
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional

if sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass


def parse_markdown_tables(content: str) -> List[Dict[str, Any]]:
    """
    解析 Markdown 中的表格，提取带有 ID 的台账行。
    支持典型列：ID, 类型, 摘要, 来源, 当前定性/严重度, 行动状态, 关闭条件/触发条件, 证据定位, 状态变更记录
    """
    items = []
    lines = content.splitlines()
    in_table = False
    headers = []
    
    current_section = "未分类"
    
    for line in lines:
        stripped = line.strip()
        # 捕获二级或三级标题作为当前上下文/章节
        if stripped.startswith("## ") or stripped.startswith("### "):
            current_section = stripped.lstrip("#").strip()
            continue
            
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.split("|")[1:-1]]
            if not cells:
                continue
                
            # 检查是否为表头分隔线
            if all(re.match(r'^:?-+:?$', c) for c in cells):
                in_table = True
                continue
                
            if not in_table:
                # 记录表头
                headers = [c.lower() for c in cells]
                continue
            else:
                # 表格数据行
                if len(cells) < len(headers):
                    cells.extend([""] * (len(headers) - len(cells)))
                row = dict(zip(headers, cells[:len(headers)]))
                
                # 匹配 ID，例如 E-05, T-12, R-13, C-01, G013, D-头像 等
                raw_id = row.get("id", "").strip()
                if not raw_id or raw_id == "---" or "id" in raw_id.lower():
                    continue
                
                # 提取纯净 ID 与类型推断
                item_id = raw_id
                item_type = row.get("类型", "").strip()
                if not item_type:
                    if item_id.startswith("E-") or item_id.startswith("E_"):
                        item_type = "缺陷"
                    elif item_id.startswith("T-") or item_id.startswith("T_"):
                        item_type = "待核"
                    elif item_id.startswith("R-") or item_id.startswith("R_"):
                        item_type = "引用规范"
                    elif item_id.startswith("C-") or item_id.startswith("C_"):
                        item_type = "确认"
                    elif item_id.startswith("D-") or item_id.startswith("D_"):
                        item_type = "决策"
                    else:
                        item_type = "其他"

                summary = row.get("摘要", "").strip()
                source = row.get("来源", "").strip()
                severity = row.get("当前定性", "").strip() or row.get("严重度", "").strip()
                status = row.get("行动状态", "").strip() or row.get("收口状态", "").strip() or row.get("状态", "").strip()
                closure_cond = row.get("关闭条件 / 触发条件", "").strip() or row.get("关闭条件", "").strip()
                evidence = row.get("证据定位", "").strip() or row.get("关闭依据", "").strip()
                history = row.get("状态变更记录", "").strip()

                # 归一化状态分类
                status_cat = "OPEN"
                if any(k in status for k in ["待复评", "待复核", "待证据", "待材料", "未复现"]):
                    status_cat = "IN_PROGRESS"
                elif "已关闭" in current_section or "留档备查" in current_section:
                    status_cat = "CLOSED"
                elif any(k in status for k in ["已关闭", "已落地", "不采纳", "结项"]):
                    status_cat = "CLOSED"
                elif any(k in status for k in ["待学科定夺", "待定夺", "待裁决", "待维护者"]):
                    status_cat = "DECISION"
                elif any(k in status for k in ["处理中", "取证中", "修复中", "评审中"]):
                    status_cat = "IN_PROGRESS"
                elif any(k in status for k in ["条件备查", "待证据", "待核", "待材料"]):
                    status_cat = "OPEN"

                # 归一化严重度分类
                sev_cat = "MEDIUM"
                if any(k in severity for k in ["硬错", "阻断", "严重", "高"]):
                    sev_cat = "BLOCKING"
                elif any(k in severity for k in ["待核验", "待学科定夺", "中"]):
                    sev_cat = "WARNING"
                elif any(k in severity for k in ["建议", "低", "提示", "优化", "一般"]):
                    sev_cat = "SUGGESTION"
                elif any(k in severity for k in ["确认", "通过"]):
                    sev_cat = "CONFIRMED"

                items.append({
                    "id": item_id,
                    "type": item_type,
                    "summary": summary,
                    "source": source,
                    "severity": severity or "待定",
                    "severity_category": sev_cat,
                    "status": status or ("已关闭" if "已关闭" in current_section else "开放"),
                    "status_category": status_cat,
                    "condition": closure_cond,
                    "evidence": evidence,
                    "history": history,
                    "section": current_section
                })
        else:
            in_table = False
            headers = []

    return items

def analyze_ledger(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """汇总分析台账数据指标"""
    total = len(items)
    closed = sum(1 for i in items if i["status_category"] == "CLOSED")
    open_items = total - closed
    decisions = sum(1 for i in items if i["status_category"] == "DECISION")
    blocking = sum(1 for i in items if i["status_category"] != "CLOSED" and i["severity_category"] == "BLOCKING")
    warnings = sum(1 for i in items if i["status_category"] != "CLOSED" and i["severity_category"] == "WARNING")
    suggestions = sum(1 for i in items if i["status_category"] != "CLOSED" and i["severity_category"] == "SUGGESTION")
    
    convergence_rate = None  # 历史表可能重复、缺失或并非当前状态；不计算比例。

    # 统计分类与来源章节
    by_type = {}
    by_source = {}
    for i in items:
        by_type[i["type"]] = by_type.get(i["type"], 0) + 1
        src = i["source"] or i["section"]
        # 简单提取章节如 ch01, ch02, ch03
        match = re.search(r'(ch\d+|chapter-\d+|框架审计)', src, re.I)
        grp = match.group(1).lower() if match else "其他/全局"
        by_source[grp] = by_source.get(grp, 0) + 1

    return {
        "total": total,
        "closed": closed,
        "open": open_items,
        "decisions": decisions,
        "blocking": blocking,
        "warnings": warnings,
        "suggestions": suggestions,
        "convergence_rate": convergence_rate,
        "by_type": by_type,
        "by_source": by_source
    }

def render_cli_dashboard(stats: Dict[str, Any], items: List[Dict[str, Any]]) -> str:
    """生成 ASCII / Markdown 控制台看板"""
    lines = []
    lines.append("=" * 80)
    lines.append("📊 评审台账静态快照（旧格式表格行）")
    lines.append("=" * 80)
    
    rate_bar_len = 30
    filled_len = 0
    bar = "█" * filled_len + "░" * (rate_bar_len - filled_len)
    
    lines.append("【处理比例】: 未计算（旧表格可能重复或含历史行）")
    lines.append(f"【总指标数】: 全部 {stats['total']} 项 | 已关闭 {stats['closed']} 项 | 开放存活 {stats['open']} 项")
    lines.append(f"【缺陷分级】: 🔴 阻断硬错: {stats['blocking']} | 🟡 待核验/中危: {stats['warnings']} | 🟢 建议改进: {stats['suggestions']} | ⚖️ 待裁决: {stats['decisions']}")
    lines.append("-" * 80)
    
    # 待决策项优先列出
    open_decision_items = [i for i in items if i["status_category"] == "DECISION"]
    if open_decision_items:
        lines.append(f"⚡ 【待人类维护者裁决项 ({len(open_decision_items)} 项)】:")
        for it in open_decision_items[:5]:
            lines.append(f"  • [{it['id']}] ({it['type']}) {it['summary']} | 来源: {it['source']} | 状态: {it['status']}")
        if len(open_decision_items) > 5:
            lines.append(f"    ... 还有 {len(open_decision_items) - 5} 项待裁决")
        lines.append("-" * 80)

    # 阻断硬错项列出
    blocking_items = [i for i in items if i["status_category"] != "CLOSED" and i["severity_category"] == "BLOCKING"]
    if blocking_items:
        lines.append(f"🚨 【阻断级未闭环项 ({len(blocking_items)} 项)】:")
        for it in blocking_items[:5]:
            lines.append(f"  • [{it['id']}] {it['summary']} (来源: {it['source']}) -> 条件: {it['condition'] or '未指定'}")
        lines.append("-" * 80)
        
    lines.append("【来源分布】: " + " | ".join(f"{k}: {v}" for k, v in stats["by_source"].items()))
    lines.append("=" * 80)
    return "\n".join(lines)

def render_html_dashboard(stats: Dict[str, Any], items: List[Dict[str, Any]], title: str = "跨学科写查台账快照") -> str:
    """生成完全自包含、美观现代化、支持筛选与搜索的交互式 HTML 看板"""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    items_json = json.dumps(items, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    
    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html.escape(title)}</title>
<style>
  :root {{
    --bg-primary: #0f172a;
    --bg-secondary: #1e293b;
    --bg-card: #334155;
    --text-primary: #f8fafc;
    --text-secondary: #94a3b8;
    --border: #475569;
    --accent-blue: #38bdf8;
    --accent-green: #4ade80;
    --accent-red: #f87171;
    --accent-yellow: #facc15;
    --accent-purple: #c084fc;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    background-color: var(--bg-primary);
    color: var(--text-primary);
    line-height: 1.5;
    padding: 24px;
  }}
  .header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid var(--border);
    padding-bottom: 16px;
    margin-bottom: 24px;
  }}
  .title-group h1 {{
    font-size: 24px;
    font-weight: 700;
    color: var(--text-primary);
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .badge {{
    font-size: 12px;
    padding: 4px 8px;
    border-radius: 9999px;
    font-weight: 600;
  }}
  .badge-open {{ background: rgba(250, 204, 21, 0.2); color: var(--accent-yellow); border: 1px solid var(--accent-yellow); }}
  .badge-closed {{ background: rgba(74, 222, 128, 0.2); color: var(--accent-green); border: 1px solid var(--accent-green); }}
  .badge-blocking {{ background: rgba(248, 113, 113, 0.2); color: var(--accent-red); border: 1px solid var(--accent-red); }}
  
  .grid-metrics {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 16px;
    margin-bottom: 24px;
  }}
  .metric-card {{
    background: var(--bg-secondary);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
  }}
  .metric-card .label {{
    font-size: 13px;
    color: var(--text-secondary);
    margin-bottom: 8px;
  }}
  .metric-card .value {{
    font-size: 28px;
    font-weight: 700;
  }}
  .progress-wrap {{
    margin-top: 8px;
    background: var(--bg-card);
    border-radius: 6px;
    height: 8px;
    overflow: hidden;
  }}
  .progress-bar {{
    height: 100%;
    background: linear-gradient(90deg, var(--accent-blue), var(--accent-green));
    width: 0%;
    transition: width 0.5s ease;
  }}
  
  .controls {{
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-bottom: 20px;
    background: var(--bg-secondary);
    padding: 14px;
    border-radius: 10px;
    border: 1px solid var(--border);
  }}
  .search-box {{
    flex: 1;
    min-width: 250px;
    background: var(--bg-primary);
    border: 1px solid var(--border);
    color: var(--text-primary);
    padding: 8px 12px;
    border-radius: 6px;
    font-size: 14px;
  }}
  .filter-select {{
    background: var(--bg-primary);
    border: 1px solid var(--border);
    color: var(--text-primary);
    padding: 8px 12px;
    border-radius: 6px;
    font-size: 14px;
  }}
  
  .table-container {{
    background: var(--bg-secondary);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    text-align: left;
    font-size: 13px;
  }}
  th, td {{
    padding: 12px 14px;
    border-bottom: 1px solid var(--border);
  }}
  th {{
    background: rgba(255, 255, 255, 0.03);
    color: var(--text-secondary);
    font-weight: 600;
  }}
  tr:hover {{
    background: rgba(255, 255, 255, 0.02);
  }}
  .tag-id {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-weight: 700;
    color: var(--accent-blue);
  }}
  .col-summary {{
    max-width: 380px;
  }}
  .col-condition {{
    max-width: 280px;
    color: var(--text-secondary);
    font-size: 12px;
  }}
</style>
</head>
<body>

<div class="header">
  <div class="title-group">
    <h1>🛡️ {html.escape(title)}</h1>
    <span class="badge badge-open">静态快照：历史表格可能含重复</span>
  </div>
  <div style="font-size: 12px; color: var(--text-secondary);">
    快照生成时间: {now_str}
  </div>
</div>

<div class="grid-metrics">
  <div class="metric-card">
    <div class="label">处理比例（旧表格未计算）</div>
    <div class="value" style="color: var(--accent-green);">未计算</div>
    <div class="progress-wrap">
      <div class="progress-bar"></div>
    </div>
  </div>
  <div class="metric-card">
    <div class="label">总台账条目 (Total)</div>
    <div class="value">{stats['total']} <span style="font-size: 14px; color: var(--text-secondary);">项</span></div>
  </div>
  <div class="metric-card">
    <div class="label">旧表识别为关闭的行（非复核结论）</div>
    <div class="value" style="color: var(--accent-blue);">{stats['closed']} <span style="font-size: 14px; color: var(--text-secondary);">项</span></div>
  </div>
  <div class="metric-card">
    <div class="label">开放待处置 / 存活 (Open)</div>
    <div class="value" style="color: var(--accent-yellow);">{stats['open']} <span style="font-size: 14px; color: var(--text-secondary);">项</span></div>
  </div>
  <div class="metric-card">
    <div class="label">阻断级硬错 (Blocking)</div>
    <div class="value" style="color: var(--accent-red);">{stats['blocking']} <span style="font-size: 14px; color: var(--text-secondary);">项</span></div>
  </div>
  <div class="metric-card">
    <div class="label">待维护者裁决 (Decisions)</div>
    <div class="value" style="color: var(--accent-purple);">{stats['decisions']} <span style="font-size: 14px; color: var(--text-secondary);">项</span></div>
  </div>
</div>

<div class="controls">
  <input type="text" id="searchInput" class="search-box" placeholder="搜索 ID、摘要、来源、证据或解约条件..." oninput="filterTable()">
  <select id="statusFilter" class="filter-select" onchange="filterTable()">
    <option value="ALL">全部状态</option>
    <option value="OPEN" selected>开放/未闭环 (Open)</option>
    <option value="CLOSED">旧表识别为关闭的行</option>
    <option value="DECISION">待维护者裁决 (Decisions)</option>
  </select>
  <select id="severityFilter" class="filter-select" onchange="filterTable()">
    <option value="ALL">全部严重度</option>
    <option value="BLOCKING">🔴 阻断硬错 (Blocking)</option>
    <option value="WARNING">🟡 待核验/中危 (Warning)</option>
    <option value="SUGGESTION">🟢 建议改进 (Suggestion)</option>
  </select>
</div>

<div class="table-container">
  <table>
    <thead>
      <tr>
        <th style="width: 80px;">ID</th>
        <th style="width: 80px;">类型</th>
        <th class="col-summary">摘要说明</th>
        <th style="width: 130px;">来源</th>
        <th style="width: 100px;">定性/严重度</th>
        <th style="width: 120px;">行动状态</th>
        <th class="col-condition">关闭条件 / 证据定位</th>
      </tr>
    </thead>
    <tbody id="tableBody">
    </tbody>
  </table>
</div>

<script>
  const rawItems = {items_json};

  function renderRows(items) {{
    const tbody = document.getElementById('tableBody');
    if (items.length === 0) {{
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding: 32px; color: var(--text-secondary);">没有找到匹配的台账记录</td></tr>';
      return;
    }}
    tbody.innerHTML = items.map(item => {{
      let sevBadge = '';
      if (item.severity_category === 'BLOCKING') {{
        sevBadge = '<span class="badge badge-blocking">' + escapeHtml(item.severity || '阻断') + '</span>';
      }} else if (item.severity_category === 'WARNING') {{
        sevBadge = '<span class="badge badge-open">' + escapeHtml(item.severity || '待核') + '</span>';
      }} else {{
        sevBadge = '<span class="badge" style="background:#334155;color:#cbd5e1;">' + escapeHtml(item.severity || '建议') + '</span>';
      }}

      let statusBadge = '';
      if (item.status_category === 'CLOSED') {{
        statusBadge = '<span class="badge badge-closed">' + escapeHtml(item.status) + '</span>';
      }} else if (item.status_category === 'DECISION') {{
        statusBadge = '<span class="badge" style="background:rgba(192,132,252,0.2);color:var(--accent-purple);border:1px solid var(--accent-purple);">' + escapeHtml(item.status) + '</span>';
      }} else {{
        statusBadge = '<span class="badge badge-open">' + escapeHtml(item.status) + '</span>';
      }}

      return `<tr>
        <td class="tag-id">${{escapeHtml(item.id)}}</td>
        <td>${{escapeHtml(item.type)}}</td>
        <td class="col-summary"><strong>${{escapeHtml(item.summary)}}</strong></td>
        <td>${{escapeHtml(item.source)}}</td>
        <td>${{sevBadge}}</td>
        <td>${{statusBadge}}</td>
        <td class="col-condition">
          ${{item.condition ? '<div><strong>条件:</strong> ' + escapeHtml(item.condition) + '</div>' : ''}}
          ${{item.evidence ? '<div><strong>证据:</strong> ' + escapeHtml(item.evidence) + '</div>' : ''}}
        </td>
      </tr>`;
    }}).join('');
  }}

  function escapeHtml(str) {{
    if (!str) return '';
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }}

  function filterTable() {{
    const search = document.getElementById('searchInput').value.toLowerCase();
    const statusVal = document.getElementById('statusFilter').value;
    const sevVal = document.getElementById('severityFilter').value;

    const filtered = rawItems.filter(i => {{
      if (statusVal !== 'ALL' && i.status_category !== statusVal) return false;
      if (sevVal !== 'ALL' && i.severity_category !== sevVal) return false;
      if (search) {{
        const fullText = (i.id + ' ' + i.summary + ' ' + i.source + ' ' + i.condition + ' ' + i.evidence + ' ' + i.status).toLowerCase();
        if (!fullText.includes(search)) return false;
      }}
      return true;
    }});

    renderRows(filtered);
  }}

  // 初始渲染
  filterTable();
</script>
</body>
</html>
"""
    return html_content

def main():
    parser = argparse.ArgumentParser(description="Agent Commons 评审台账解析与静态快照看板")
    parser.add_argument("--file", "-f", default="c:/git_work/socio-protocolics/.local/评审台账.md", help="指定待解析的 Markdown 台账路径")
    parser.add_argument("--structured", action="store_true", help="读取显式四维状态 JSON（推荐）")
    parser.add_argument("--cli", action="store_true", help="打印终端/控制台 Markdown 概览")
    parser.add_argument("--html", "-o", help="输出单文件 HTML 交互看板路径")
    parser.add_argument("--json", help="输出 JSON 结构化数据路径")
    
    args = parser.parse_args()
    
    ledger_path = Path(args.file)
    if not ledger_path.exists():
        print(f"❌ 错误: 台账文件不存在: {ledger_path}", file=sys.stderr)
        sys.exit(1)
        
    if args.structured:
        import review_state
        try:
            obj, sha = review_state.load(ledger_path)
            if args.html:
                target = Path(args.html)
                if target.resolve() == ledger_path.resolve():
                    raise ValueError("看板不能覆盖源文件")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(review_state.render(obj, sha, ledger_path), encoding="utf-8")
                print("已生成静态快照:", target, "SHA-256:", sha)
            if args.json:
                target = Path(args.json)
                if target.resolve() == ledger_path.resolve():
                    raise ValueError("导出不能覆盖源文件")
                target.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding="utf-8")
            if args.cli or (not args.html and not args.json):
                for item in obj['items']:
                    print(item['id'], '|', item['summary'], '|', ' / '.join(item[k] for k in review_state.FIELDS))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            parser.exit(2, "错误: " + str(exc) + "\n")
        return
    print("提示：旧Markdown解析仅展示表格行，可能含重复/历史判断；比例不计算。建议使用 --structured。", file=sys.stderr)
    try:
        content = ledger_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = ledger_path.read_text(encoding="gbk", errors="ignore")
        
    items = parse_markdown_tables(content)
    stats = analyze_ledger(items)
    
    if args.json:
        out_json = Path(args.json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps({"stats": stats, "items": items}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ JSON 数据已导出到: {out_json}")
        
    if args.html:
        out_html = Path(args.html)
        out_html.parent.mkdir(parents=True, exist_ok=True)
        html_code = render_html_dashboard(stats, items)
        out_html.write_text(html_code, encoding="utf-8")
        print(f"✅ 交互式 HTML 看板已生成: {out_html}")
        
    # 默认如果没指定 html 或 json，或者明确指定了 --cli，打印 CLI 结果
    if args.cli or (not args.html and not args.json):
        print(render_cli_dashboard(stats, items))

if __name__ == "__main__":
    main()
