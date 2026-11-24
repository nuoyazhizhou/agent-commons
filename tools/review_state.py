#!/usr/bin/env python3
"""Versioned review records and a bounded, manually updated HTML snapshot."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import tempfile
from datetime import datetime, timezone

FIELDS = ('decision', 'revision', 'review', 'evidence')
VALUES = {
    'decision': {'待裁决', '采纳', '部分采纳', '不采纳', '撤回', '待材料'},
    'revision': {'未修改', '已修改', '暂不修改', '不适用'},
    'review': {'未复核', '待复核', '通过', '仍有问题', '不适用'},
    'evidence': {'待核', '原文已核', '仅二手', '材料缺口', '未独立复现', '不适用'},
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def load(path):
    data = path.read_bytes()
    obj = json.loads(data.decode('utf-8'))
    if obj.get('schema_version') != 1 or not isinstance(obj.get('items'), list):
        raise ValueError('需要 schema_version=1 和 items 数组')
    seen = set()
    for item in obj['items']:
        if not isinstance(item, dict) or not item.get('id') or item['id'] in seen:
            raise ValueError('问题 ID 缺失或重复')
        seen.add(item['id'])
        if not item.get('summary') or not item.get('source') or not isinstance(item.get('history'), list):
            raise ValueError(item['id'] + ': 缺少摘要、来源或变更记录')
        for key in FIELDS:
            if item.get(key) not in VALUES[key]:
                raise ValueError(item['id'] + ': 无效状态 ' + key)
    return obj, digest(data)

def _change_locked(path, issue_id, pairs, reason, expected):
    obj, sha = load(path)
    if sha != expected:
        raise ValueError('文件哈希已变化，先重新读取；未写入')
    item = next((i for i in obj['items'] if i['id'] == issue_id), None)
    if item is None:
        raise ValueError('未找到问题 ID')
    changes = {}
    for pair in pairs:
        key, sep, value = pair.partition('=')
        if not sep or key not in FIELDS or value not in VALUES[key] or key in changes:
            raise ValueError('状态格式无效或重复: ' + pair)
        changes[key] = value
    if not changes or not reason.strip():
        raise ValueError('至少设置一项状态并提供变更依据')
    old = {k: item[k] for k in changes}
    if all(old[k] == v for k, v in changes.items()):
        raise ValueError('状态未变化')
    item.update(changes)
    item['history'].append({'at_utc': datetime.now(timezone.utc).isoformat(),
                            'before': old, 'after': changes, 'reason': reason})
    out = (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    # Avoid a stale read overwriting another edit between planning and replacement.
    if digest(path.read_bytes()) != expected:
        raise ValueError('文件在写入前变化，未写入')
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name+'.', delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(out)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return digest(out)

def change(path, issue_id, pairs, reason, expected):
    # Exclusive lock coordinates writers using this command. External editors
    # must still coordinate; the SHA-256 check detects changes before commit.
    lock = path.with_name(path.name + '.review.lock')
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError('另一个状态更新持有锁；未写入')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(str(os.getpid()))
        return _change_locked(path, issue_id, pairs, reason, expected)
    finally:
        lock.unlink(missing_ok=True)

def render(obj, sha, source):
    e = lambda x: html.escape(str(x), quote=True)
    rows = []
    for item in obj['items']:
        cells = [item['id'], item['summary']] + [item[k] for k in FIELDS] + [item['source']]
        events = ''.join('<li>'+e(h.get('at_utc', ''))+'：'+e(h.get('before', {}))+' → '+e(h.get('after', {}))+'；'+e(h.get('reason', ''))+'</li>' for h in item['history'])
        history = '<details><summary>变更记录（'+str(len(item['history']))+'）</summary><ol>'+events+'</ol></details>'
        rows.append('<tr>' + ''.join('<td>'+e(c)+'</td>' for c in cells) + '<td>'+history+'</td></tr>')
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>评审状态快照</title><style>body{font:16px system-ui,sans-serif;margin:2em auto;max-width:1300px;padding:0 1em;color:#233344}h1{font-size:1.7em} .note{background:#eef5fa;padding:1em;border-radius:8px}input{padding:.65em;width:min(35em,90%);border:1px solid #aaa;border-radius:6px}table{border-collapse:collapse;width:100%;margin-top:1em}th,td{padding:.65em;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}th{background:#eff4f8}td:first-child{font-weight:700;white-space:nowrap}.scroll{overflow:auto}small{overflow-wrap:anywhere}</style>
<h1>评审状态快照</h1><div class="note">数据范围：'''+e(obj.get('title', '未命名'))+'''；共 '''+str(len(rows))+''' 个明确登记的问题。四种状态分别记录，非理论正确率或自动验收；这是生成时的静态快照，数据变更后须重新生成。</div>
<p><small>来源：'''+e(source)+'''<br>源文件 SHA-256：'''+e(sha)+'''</small></p><input id="q" placeholder="搜索编号、摘要、状态或来源" aria-label="搜索">
<div class="scroll"><table><thead><tr><th>编号</th><th>摘要</th><th>裁决</th><th>修订</th><th>复核</th><th>证据</th><th>来源定位</th><th>变更轨迹</th></tr></thead><tbody>'''+''.join(rows)+'''</tbody></table></div>
<script>document.querySelector('#q').addEventListener('input',function(){let q=this.value.toLocaleLowerCase();document.querySelectorAll('tbody tr').forEach(r=>r.hidden=!r.textContent.toLocaleLowerCase().includes(q))})</script></html>'''

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('show'); p.add_argument('file')
    p = sub.add_parser('render'); p.add_argument('file'); p.add_argument('--html', required=True)
    p = sub.add_parser('set'); p.add_argument('file'); p.add_argument('--id', required=True)
    p.add_argument('--set', action='append', required=True); p.add_argument('--reason', required=True)
    p.add_argument('--expect-sha256', required=True)
    args = ap.parse_args(); path = Path(args.file)
    try:
        if args.cmd == 'set':
            print('已更新；SHA-256:', change(path, args.id, args.set, args.reason, args.expect_sha256))
        else:
            obj, sha = load(path)
            if args.cmd == 'show':
                print(json.dumps({'source': str(path), 'sha256': sha, 'items': obj['items']}, ensure_ascii=False, indent=2))
            else:
                target = Path(args.html)
                if target.resolve() == path.resolve():
                    raise ValueError('看板不能覆盖源文件')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(render(obj, sha, path), encoding='utf-8')
                print('已生成静态快照:', target, '源 SHA-256:', sha)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        ap.exit(2, '错误: '+str(exc)+'\n')

if __name__ == '__main__':
    main()
