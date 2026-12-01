#!/usr/bin/env python3
"""列出博客现有文章已经用过的 tag 及使用篇数（不含草稿）。

用法:
    python3 list_tags.py                # 按使用次数降序，附所属分类
    python3 list_tags.py --min-count 2  # 只看至少 2 篇在用的 tag
    python3 list_tags.py --json         # 结构化输出
    python3 list_tags.py --search 推测   # 按子串过滤，判断新 tag 是否已存在

统计口径:
    - 只统计 content/posts/**/*.md 中 draft 不为 true 的文章（.en.md 也算一篇）。
    - 只读 front matter 里的 tags 字段，不读正文。
    - 同一篇文章里重复写的 tag 只算一次。
    - tag 比较前做去空白和大小写归一，输出时保留第一次出现的大小写写法。

兼容 Python 3.8+，仅使用标准库。
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.S)
# tags 既可能写成块列表，也可能写成行内列表
BLOCK_ITEM_RE = re.compile(r"^\s*-\s+(.+?)\s*$")


def repo_root():
    """定位博客仓库根目录：优先 PYTHONPATH，其次当前目录，最后按脚本位置往上找。"""
    import os

    candidates = [Path(p).resolve() for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    candidates.append(Path.cwd())
    here = Path(__file__).resolve()
    candidates.extend(here.parents)
    for candidate in candidates:
        if (candidate / "hugo.yml").is_file():
            return candidate
    print("错误: 找不到博客仓库根目录（没有 hugo.yml）。请在博客仓库内运行，"
          "或设置 PYTHONPATH 指向仓库根目录。", file=sys.stderr)
    raise SystemExit(2)


def strip_quotes(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value.strip()


def parse_tags(fm_lines):
    """返回 (tags 列表, categories 列表)；无法识别时返回空列表。"""
    tags, categories = [], []
    section = None
    for line in fm_lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        top_level = not line.startswith((" ", "\t", "-"))
        if top_level:
            key, _, rest = line.partition(":")
            key = key.strip()
            rest = rest.strip()
            if key in ("tags", "categories"):
                section = key
                if rest.startswith("["):                       # 行内列表 tags: [a, b]
                    items = [strip_quotes(x) for x in rest.strip("[]").split(",") if x.strip()]
                elif rest:                                      # tags: a
                    items = [strip_quotes(rest)]
                else:
                    items = []
                (tags if key == "tags" else categories).extend(i for i in items if i)
                if not rest:
                    section = key
                else:
                    section = None
                continue
            section = None
            continue
        if section:                                             # 块列表里的 - 项
            m = BLOCK_ITEM_RE.match(line)
            if m:
                (tags if section == "tags" else categories).append(strip_quotes(m.group(1)))
    return tags, categories


def collect(root):
    stats = Counter()
    display = {}
    cats_of = defaultdict(Counter)
    posts = []
    drafts = 0
    missing_tags = 0
    for path in sorted((root / "content/posts").rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        m = FRONT_MATTER_RE.match(text)
        if not m:
            continue
        fm_lines = m.group(1).splitlines()
        fm_text = "\n".join(fm_lines)
        if re.search(r"^\s*draft:\s*true\s*$", fm_text, re.M | re.I):
            drafts += 1
            continue
        tags, cats = parse_tags(fm_lines)
        posts.append(path)
        if not tags:
            missing_tags += 1
        for tag in tags:
            key = tag.casefold()
            stats[key] += 1
            display.setdefault(key, tag)
            for cat in cats or ["(无分类)"]:
                cats_of[key][cat] += 1
    return stats, display, cats_of, posts, drafts, missing_tags


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="list_tags.py",
        description="列出非草稿文章已在使用的 tag 及使用篇数。",
    )
    parser.add_argument("--min-count", type=int, default=1, help="只显示至少 N 篇在用的 tag，默认 1")
    parser.add_argument("--search", help="按子串过滤（不区分大小写），用于判断某个新 tag 是否已存在")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.min_count < 1:
        parser.error("--min-count 必须 ≥ 1")

    root = repo_root()
    stats, display, cats_of, posts, drafts, missing = collect(root)

    rows = []
    for key, count in stats.items():
        name = display[key]
        if args.search and args.search.casefold() not in key:
            continue
        if count < args.min_count:
            continue
        rows.append({
            "tag": name,
            "count": count,
            "categories": [c for c, _ in cats_of[key].most_common()],
        })
    rows.sort(key=lambda r: (-r["count"], r["tag"].casefold()))

    if args.json:
        print(json.dumps({
            "posts": len(posts),
            "drafts_skipped": drafts,
            "posts_without_tags": missing,
            "unique_tags": len(rows),
            "tags": rows,
        }, ensure_ascii=False, indent=2))
        return 0

    print(f"文章 {len(posts)} 篇（已排除草稿 {drafts} 篇，其中 {missing} 篇没有 tag），"
          f"共 {len(rows)} 个 tag\n")
    print(f"{'篇数':>4}  {'tag':<24} 分类")
    print(f"{'-' * 4:>4}  {'-' * 24} {'-' * 20}")
    for r in rows:
        print(f"{r['count']:>4}  {r['tag']:<24} {' / '.join(r['categories'][:3])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())