#!/usr/bin/env python3
"""输出当前本地时间，供文章 front matter、文件名与图片目录使用。

用法:
    python3 now.py                 # 2026-11-25 16:43:21
    python3 now.py --format date   # 2026-11-25
    python3 now.py --format year   # 2026
    python3 now.py --all           # Date / Datetime / Year 三行
    python3 now.py --json          # 结构化输出
    python3 now.py --timezone Asia/Shanghai   # 指定时区（需 tzdata）

兼容 Python 3.9，仅使用标准库。
"""

import argparse
import json
import sys
from datetime import datetime

try:  # Python 3.9+
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - 极旧解释器
    ZoneInfo = None

FORMATS = ("datetime", "date", "year")


def local_now(timezone_name):
    now = datetime.now()
    if timezone_name:
        if ZoneInfo is None:
            raise ValueError("当前 Python 不支持 zoneinfo，无法指定 --timezone")
        try:
            now = datetime.now(ZoneInfo(timezone_name))
        except Exception as exc:
            raise ValueError(f"无法解析时区 {timezone_name!r}: {exc}")
    return now.astimezone()


def build_values(now):
    return {
        "date": now.strftime("%Y-%m-%d"),
        "datetime": now.strftime("%Y-%m-%d %H:%M:%S"),
        "year": now.strftime("%Y"),
        "timezone": now.strftime("%Z %z").strip(),
    }


def build_parser():
    parser = argparse.ArgumentParser(
        prog="now.py",
        description="输出当前时间，用于文章 front matter（date）、文件名与图片目录。",
        add_help=True,
    )
    parser.add_argument(
        "--format",
        choices=FORMATS,
        default="datetime",
        help="输出格式：datetime（默认，YYYY-MM-DD HH:MM:SS）、date（YYYY-MM-DD）、year（YYYY）",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="一次输出 Date / Datetime / Year 三行，三个值取自同一时刻",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="输出 JSON 对象，包含 date / datetime / year / timezone",
    )
    parser.add_argument(
        "--timezone",
        metavar="AREA/CITY",
        help="使用指定 IANA 时区（如 Asia/Shanghai），默认跟随系统本地时区",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.all and args.json:
        parser.error("--all 与 --json 只能二选一")

    try:
        now = local_now(args.timezone)
    except ValueError as exc:
        parser.error(str(exc))

    values = build_values(now)

    if args.json:
        print(json.dumps(values, ensure_ascii=False))
        return 0

    if args.all:
        print(f"Date: {values['date']}")
        print(f"Datetime: {values['datetime']}")
        print(f"Year: {values['year']}")
        return 0

    print(values[args.format])
    return 0


if __name__ == "__main__":
    sys.exit(main())