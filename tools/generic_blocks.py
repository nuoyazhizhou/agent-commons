#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""generic_blocks —— 通用长文分块读取与哈希锁定编辑工具

对带 `<!-- PREFIX:BEGIN id -->` / `<!-- PREFIX:END id -->` 注释标签的任意长文，
按块定位读取与哈希锁定替换，降低长文档场景的上下文消耗与并发写冲突风险。
是 whitepaper_blocks.py 的平台无关泛化版：标签前缀、目标文件均可参数化。

子命令：
  list     列出全部块：ID / 行数 / 字节 / 正文 SHA-256 / 标题（首个标题行）
  read     仅输出指定块的正文（不含标签）；哈希写入标准错误；--out 导出新文件
  replace  按 --expect-sha256 锁定原正文后整块替换；默认仅预览 diff，
           明确 --write 才写入；写入前自动备份原文件

标签规则（违反即拒绝操作）：
  * BEGIN/END 必须成对、顺序出现，ID 在一对内一致
  * 不允许嵌套或交叉；ID 在全文档内唯一
  * 围栏代码块（``` 或 ~~~）内的标签不计为真实边界

参数：
  --file PATH    目标文件（默认当前目录；相对路径按当前工作目录解析）
  --prefix PFX   标签前缀，默认 SP（如 `<!-- SP:BEGIN chapter-01 -->`）
  --expect-sha256 <64位十六进制>   replace 时锁定原正文哈希，不匹配即拒绝
  --write                          replace 明确写入；缺省只预览
  --out PATH                       read 导出正文到新文件（拒绝覆盖已有文件）
  --json                           list 输出结构化结果

依赖：Python 3.8+，仅标准库。
退出码：0 成功；1 操作被拒绝（结构/哈希/锁冲突等）；2 参数错误。
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

LOCK_SUFFIX = ".blocks.lock"
BACKUP_DIRNAME = ".blocks-backup"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def marker_pattern(prefix: str) -> re.Pattern:
    pfx = re.escape(prefix)
    return re.compile(
        (r'<!--\s+%s:(BEGIN|END)\s+([A-Za-z][A-Za-z0-9_-]*)\s*-->' % pfx).encode()
    )


class BlockError(Exception):
    pass


class Block:
    __slots__ = ("id", "start", "end", "title_start")

    def __init__(self, bid, start, end):
        self.id = bid
        self.start = start          # BEGIN 所在行的下一行行首
        self.end = end              # END 所在行的行首

    def body(self, data: bytes) -> bytes:
        return data[self.start:self.end]

    def title(self, data: bytes) -> str:
        for raw in self.body(data).splitlines():
            text = raw.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            if text.startswith("<a id=") or text.startswith("<!--"):
                continue
            return re.sub(r"^#{1,6}\s+", "", text)[:60]
        return ""

    def metadata(self, data: bytes) -> dict:
        body = self.body(data)
        return {"id": self.id,
                "lines": body.count(b"\n") + (1 if body and not body.endswith(b"\n") else 0),
                "bytes": len(body),
                "sha256": digest(body),
                "title": self.title(data)}


def fenced_spans(data: bytes):
    """返回围栏代码块内的字节区间，块内标签不计为真实边界。"""
    spans, fence, start = [], None, None
    for m in re.finditer(rb"^(```|~~~)", data, re.M):
        token = m.group(1)
        if fence is None:
            fence, start = token, m.start()
        elif token == fence:
            spans.append((start, m.end()))
            fence = None
    if fence is not None:
        spans.append((start, len(data)))
    return spans


def in_fenced(pos, spans):
    return any(a <= pos < b for a, b in spans)


def parse_blocks(data: bytes, prefix: str):
    pat = marker_pattern(prefix)
    spans = fenced_spans(data)
    blocks, active, last_title = [], [], None
    for m in pat.finditer(data):
        if in_fenced(m.start(), spans):
            continue
        kind, bid = m.group(1).decode(), m.group(2).decode()
        line_start = data.rfind(b"\n", 0, m.start()) + 1
        if kind == "BEGIN":
            if active:
                raise BlockError(f"nested BEGIN '{bid}' inside '{active[-1][0]}'")
            nl = data.find(b"\n", m.end())
            body_start = (nl + 1) if nl != -1 else len(data)
            active.append((bid, body_start))
        else:
            if not active:
                raise BlockError(f"unmatched END at byte {m.start()}: {bid}")
            cur, body_start = active.pop()
            if cur != bid:
                raise BlockError(f"crossed blocks: expected END '{cur}', got '{bid}'")
            if any(b.id == bid for b in blocks):
                raise BlockError(f"duplicate id: {bid}")
            end = data.rfind(b"\n", 0, m.start()) + 1
            blocks.append(Block(bid, body_start, end))
    if active:
        raise BlockError(f"missing END for {active[0][0]}")
    return blocks


def find_block(blocks, bid):
    for b in blocks:
        if b.id == bid:
            return b
    raise BlockError(f"block not found: {bid}")


def load_document(path):
    if not path.exists():
        raise BlockError(f"file not found: {path}")
    return path.read_bytes()


def plan_replace(path, prefix, bid, replacement, expected_sha256):
    data = load_document(path)
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256 or ""):
        raise BlockError("--expect-sha256 must be 64 hex chars")
    block = find_block(parse_blocks(data, prefix), bid)
    if digest(block.body(data)) != expected_sha256.lower():
        raise BlockError(
            f"sha256 mismatch for {bid}: document has {digest(block.body(data))}, "
            f"caller expected {expected_sha256.lower()}")
    new_data = data[:block.start] + replacement + data[block.end:]
    check = parse_blocks(new_data, prefix)
    find_block(check, bid)  # 替换后结构仍须合法
    return new_data


def acquire_lock(path):
    lock = path.with_name(path.name + LOCK_SUFFIX)
    if lock.exists():
        raise BlockError(f"write lock held: {lock}（另一编辑会话进行中）")
    lock.write_text(str(os.getpid()), encoding="utf-8")
    return lock


def release_lock(path):
    lock = path.with_name(path.name + LOCK_SUFFIX)
    try:
        lock.unlink()
    except FileNotFoundError:
        pass


def do_replace(path, prefix, args):
    replacement = Path(args.from_file).read_bytes()
    if replacement and not replacement.endswith(b"\n"):
        raise BlockError("replacement must end with a newline (no missing EOF newline)")
    new_data = plan_replace(path, prefix, args.id, replacement, args.expect_sha256)

    if not args.write:
        sys.stdout.write(f"--- preview (not written; pass --write to apply) ---\n")
        sys.stdout.write(f"new document bytes: {len(new_data)}\n")
        sys.stdout.write(f"replacement bytes: {len(replacement)}\n")
        return 0

    lock = acquire_lock(path)
    try:
        backup_dir = path.parent / BACKUP_DIRNAME
        backup_dir.mkdir(exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = backup_dir / f"{path.name}.{stamp}.bak"
        backup.write_bytes(path.read_bytes())
        tmp = path.with_name(path.name + ".blocks-tmp")
        tmp.write_bytes(new_data)
        os.replace(tmp, path)
        print(f"written: {path}\nbackup: {backup}", file=sys.stderr)
    finally:
        release_lock(path)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="通用长文分块读取与哈希锁定编辑")
    ap.add_argument("--file", required=True, help="目标长文文件")
    ap.add_argument("--prefix", default="SP", help="标签前缀（默认 SP）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="列出全部块")
    p_list.add_argument("--json", action="store_true")

    p_read = sub.add_parser("read", help="输出指定块正文")
    p_read.add_argument("id")
    p_read.add_argument("--out", help="导出到新文件（拒绝覆盖）")

    p_rep = sub.add_parser("replace", help="哈希锁定整块替换")
    p_rep.add_argument("id")
    p_rep.add_argument("--from-file", required=True)
    p_rep.add_argument("--expect-sha256", required=True)
    p_rep.add_argument("--write", action="store_true", help="明确写入（缺省仅预览）")

    args = ap.parse_args(argv)
    path = Path(args.file)

    try:
        data = load_document(path)
        blocks = parse_blocks(data, args.prefix)

        if args.cmd == "list":
            if args.json:
                print(json.dumps({"document_sha256": digest(data),
                                  "blocks": [b.metadata(data) for b in blocks]},
                                 ensure_ascii=False, indent=2))
            else:
                for b in blocks:
                    m = b.metadata(data)
                    print(f"{m['id']}\t{m['lines']} lines\t{m['bytes']} bytes\t"
                          f"{m['sha256']}\t{m['title']}")
            return 0

        if args.cmd == "read":
            block = find_block(blocks, args.id)
            body = block.body(data)
            if args.out:
                out = Path(args.out)
                if out.exists():
                    raise BlockError(f"--out refuses to overwrite existing file: {out}")
                out.write_bytes(body)
                print(f"exported: {out}", file=sys.stderr)
            else:
                sys.stdout.buffer.write(body)
            print(f"sha256={digest(body)}", file=sys.stderr)
            return 0

        if args.cmd == "replace":
            return do_replace(path, args.prefix, args)

    except BlockError as e:
        print(f"[generic_blocks] {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
