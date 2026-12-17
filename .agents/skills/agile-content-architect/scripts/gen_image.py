#!/usr/bin/env python3
"""对 aigc-toolkit 生成的图片做后处理：改名、转成 WebP 并落盘。

用法:
    python3 gen_image.py "<TMP>/hero_gen.png" --slug my-post --date 2026-11-25 \\
        --name hero --alt "图片说明"

图片固定落在 static/imgs/posts/<date>-<slug>/<name>.webp，不接受自定义目录。
<TMP> 指系统临时目录（可用 tempfile.gettempdir() 获取）。
提示词撰写、生图调用由 Agent 按 aigc-toolkit 技能完成。

退出码: 0 成功 / 2 参数或路径非法 / 3 转换失败（目标文件未写入）。
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NoReturn

DEFAULT_QUALITY = 82

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def die(code: int, message: str) -> NoReturn:
    """打印错误并以指定退出码结束进程（永不正常返回）。"""
    print(f"错误: {message}", file=sys.stderr)
    raise SystemExit(code)


def repo_root() -> Path:
    candidates = [Path(p).resolve() for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    candidates.append(Path.cwd())
    here = Path(__file__).resolve()
    candidates.extend(here.parents)
    for candidate in candidates:
        if (candidate / "hugo.yml").is_file():
            return candidate
    die(2, f"无法定位博客仓库根目录（未找到 hugo.yml）：{here}")


def image_size(path: Path) -> tuple[int, int] | None:
    """读取 PNG / JPEG / WebP 的宽高，无法识别返回 None。"""
    data = path.read_bytes()
    n = len(data)

    # PNG
    if n >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        return struct.unpack(">II", data[16:24])

    # WebP (RIFF....WEBP)
    if n >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
            raw_w, raw_h = struct.unpack("<HH", data[26:30])
            return raw_w & 0x3FFF, raw_h & 0x3FFF
        if chunk == b"VP8L" and data[20] == 0x2F:
            bits = struct.unpack("<I", data[21:25])[0]
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if chunk == b"VP8X":
            w = int.from_bytes(data[24:27], "little") + 1
            h = int.from_bytes(data[27:30], "little") + 1
            return w, h
        return None

    # JPEG
    if n >= 4 and data[:2] == b"\xff\xd8":
        pos = 2
        while pos + 1 < n:
            if data[pos] != 0xFF:
                pos += 1
                continue
            # 跳过连续 0xFF 填充字节
            while pos + 1 < n and data[pos + 1] == 0xFF:
                pos += 1
            if pos + 1 >= n:
                break
            marker = data[pos + 1]
            # 无长度载荷的独立标记
            if marker in (0x00, 0x01, 0xD8) or (0xD0 <= marker <= 0xD7):
                pos += 2
                continue
            # EOI / SOS 之后不再包含 SOF 帧头
            if marker in (0xD9, 0xDA):
                break
            if pos + 4 > n:
                break
            length = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
            if length < 2:
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
                if pos + 9 <= n:
                    height, width = struct.unpack(">HH", data[pos + 5 : pos + 9])
                    return width, height
                break
            pos += 2 + length

    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gen_image.py",
        description="对已生成的图片做后处理（改名、转 WebP），写入文章图片目录。",
    )
    parser.add_argument("source", help="待后处理的图片文件（PNG / JPEG / WebP）")
    parser.add_argument("--slug", required=True, help="文章 slug，如 my-post")
    parser.add_argument("--date", required=True, help="文章日期 YYYY-MM-DD，取自 now.py 的 Date")
    parser.add_argument("--name", default="hero", help="文件名主体，默认 hero（小写英文与连字符）")
    parser.add_argument("--quality", type=int, default=DEFAULT_QUALITY, help=f"WebP 质量，默认 {DEFAULT_QUALITY}")
    parser.add_argument("--alt", help="图片 alt 文案")
    parser.add_argument("--force", action="store_true", help="目标 WebP 已存在时覆盖")
    parser.add_argument("--keep-original", action="store_true", help="保留原始图片到目标目录，便于排查")
    parser.add_argument("--dry-run", action="store_true", help="只打印将要执行的操作，不写文件")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not SLUG_RE.match(args.slug):
        parser.error("--slug 只能是小写英文、数字和单个连字符")
    if not DATE_RE.match(args.date):
        parser.error("--date 必须是 YYYY-MM-DD，取自 now.py 的 Date")
    if not NAME_RE.match(args.name):
        parser.error("--name 只能是小写英文、数字和连字符")
    if not 1 <= args.quality <= 100:
        parser.error("--quality 必须在 1-100 之间")

    source = Path(args.source)
    if not source.is_file():
        parser.error(f"源图片不存在: {source}")
    if source.suffix.lower() not in IMAGE_SUFFIXES:
        parser.error(f"源图片格式不支持: {source.suffix or '（无扩展名）'}（支持 PNG / JPEG / WebP）")
    actual = image_size(source)
    if actual is None:
        die(2, f"无法识别图片格式: {source}")

    root = repo_root()
    image_dir = root / "static/imgs/posts" / f"{args.date}-{args.slug}"
    target = image_dir / f"{args.name}.webp"

    if source.resolve() == target.resolve():
        parser.error(f"源图片与目标文件相同，无法原地后处理: {source}")
    if target.exists() and not args.force:
        parser.error(f"目标文件已存在: {target.relative_to(root)}（确认覆盖请加 --force）")

    if args.dry_run:
        print(f"源图片: {source} ({actual[0]}x{actual[1]})")
        print(f"输出目录: {image_dir.relative_to(root)}")
        print(f"最终文件: {target.relative_to(root)}")
        print(f"cwebp -quiet -q {args.quality} {source} -o <tmp>/{args.name}.webp")
        return 0

    if shutil.which("cwebp") is None:
        die(3, "找不到 cwebp 命令，请先安装 webp 工具链")

    with tempfile.TemporaryDirectory(prefix="gen_image_") as tmp:
        tmp_webp = Path(tmp) / f"{args.name}.webp"

        # 1. 如需保留原图，先落盘到目标目录（避免后续转换失败白费生成额度）
        kept_path = None
        if args.keep_original:
            image_dir.mkdir(parents=True, exist_ok=True)
            suffix = source.suffix.lower()
            orig_name = f"{args.name}.orig.webp" if suffix == ".webp" else f"{args.name}{suffix}"
            kept_path = image_dir / orig_name
            shutil.copy2(source, kept_path)

        # 2. 在临时目录转 WebP
        try:
            convert = subprocess.run(
                ["cwebp", "-quiet", "-q", str(args.quality), str(source), "-o", str(tmp_webp)],
                capture_output=True, text=True, timeout=60,
            )
        except subprocess.TimeoutExpired:
            die(3, "cwebp 转换超时（超过 60 秒）")
        except OSError as exc:
            die(3, f"调用 cwebp 失败: {exc}")

        if convert.returncode != 0 or not tmp_webp.is_file():
            detail = (convert.stderr or convert.stdout).strip()
            if kept_path:
                detail += f"\n原始图片已保留在: {kept_path.relative_to(root)}"
            else:
                detail += "\n（目标文件未写入；如需保留原图排查，请加 --keep-original）"
            die(3, f"cwebp 转换失败（退出码 {convert.returncode}）\n{detail}")

        # 3. 全部成功后再写入目标位置
        image_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(tmp_webp), str(target))

    # 4. 输出结果
    rel_target = target.relative_to(root).as_posix()
    web_rel = rel_target[len("static/"):]
    size_kb = target.stat().st_size / 1024
    print(f"已生成: {rel_target} ({actual[0]}x{actual[1]}, {size_kb:.1f} KB)")
    if kept_path:
        print(f"已保留原图: {kept_path.relative_to(root).as_posix()}")

    alt = args.alt or ""
    print("\n正文引用:")
    print(f"![{alt}]({web_rel})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
