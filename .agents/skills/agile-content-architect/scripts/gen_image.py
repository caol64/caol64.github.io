#!/usr/bin/env python3
"""生成文章配图：调用 llm img 出图，转成 WebP，并清理临时产物。

用法:
    python3 gen_image.py --slug my-post --date 2026-11-25 \\
        --prompt "一只在太空里的猫" --name hero --width 1280 --height 720

    # 封面图（固定 1280x545）
    python3 gen_image.py --slug my-post --date 2026-11-25 \\
        --prompt "..." --cover

图片固定落在 static/imgs/posts/<date>-<slug>/<name>.webp，不接受自定义目录。

退出码: 0 成功 / 2 参数或路径非法（未调用 API）/ 3 生成或转换失败（已清理中间产物）。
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

DEFAULT_MODEL = "Qwen/Qwen-Image-2.1-Turbo"
DEFAULT_PROVIDER = "modelscope"
DEFAULT_QUALITY = 82
DEFAULT_TIMEOUT = 180

BODY_MIN_WIDTH = 1280
COVER_SIZE = (1280, 545)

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
        description="为文章生成配图（调用 llm img），并转换为 WebP。",
    )
    parser.add_argument("--slug", required=True, help="文章 slug，如 my-post")
    parser.add_argument("--date", required=True, help="文章日期 YYYY-MM-DD，取自 now.py 的 Date")
    prompt = parser.add_mutually_exclusive_group(required=True)
    prompt.add_argument("--prompt", help="图片描述")
    prompt.add_argument("-i", "--input", help="从文件读取图片描述")
    parser.add_argument("--name", default="hero", help="文件名主体，默认 hero（小写英文与连字符）")
    parser.add_argument("--width", type=int, help="宽度像素，默认 1280；正文图不得小于 1280")
    parser.add_argument("--height", type=int, help="高度像素，默认 720；封面模式请省略")
    parser.add_argument("--cover", action="store_true", help="封面模式，固定 1280x545")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"生图模型，默认 {DEFAULT_MODEL}")
    parser.add_argument("--provider", default=DEFAULT_PROVIDER, help=f"提供商，默认 {DEFAULT_PROVIDER}")
    parser.add_argument("--quality", type=int, default=DEFAULT_QUALITY, help=f"WebP 质量，默认 {DEFAULT_QUALITY}")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help=f"生图超时秒数，默认 {DEFAULT_TIMEOUT}")
    parser.add_argument("--alt", help="图片 alt 文案（封面模式或正文引用）")
    parser.add_argument("--force", action="store_true", help="目标 WebP 已存在时覆盖")
    parser.add_argument("--keep-original", action="store_true", help="保留原始图片到目标目录，便于排查")
    parser.add_argument("--dry-run", action="store_true", help="只打印将要执行的命令，不调用接口")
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
    if args.timeout <= 0:
        parser.error("--timeout 必须为正整数")

    if args.cover:
        if args.width is not None or args.height is not None:
            parser.error("--cover 时尺寸固定为 1280x545，不要传 --width / --height")
        width, height = COVER_SIZE
    else:
        width = args.width if args.width is not None else BODY_MIN_WIDTH
        height = args.height if args.height is not None else 720
        if width < BODY_MIN_WIDTH:
            parser.error(f"正文配图宽度不得小于 {BODY_MIN_WIDTH}px")
        if height <= 0:
            parser.error("--height 必须为正整数")

    prompt = args.prompt
    if args.input:
        prompt_path = Path(args.input)
        if not prompt_path.is_file():
            parser.error(f"提示词文件不存在: {args.input}")
        prompt = prompt_path.read_text(encoding="utf-8").strip()
    if not prompt:
        parser.error("图片描述不能为空")

    root = repo_root()
    image_dir = root / "static/imgs/posts" / f"{args.date}-{args.slug}"
    target = image_dir / f"{args.name}.webp"

    if target.exists() and not args.force:
        parser.error(f"目标文件已存在: {target.relative_to(root)}（确认覆盖请加 --force）")

    if args.dry_run:
        print(f"提示词: {prompt}")
        print(f"输出目录: {image_dir.relative_to(root)}")
        print(f"最终文件: {target.relative_to(root)}")
        print(f"尺寸: {width}x{height}")
        print(
            f"llm img {prompt!r} -m {args.model} -p {args.provider} "
            f"--size {width}x{height} -o <tmp>/{args.name}.png"
        )
        print(f"cwebp -quiet -q {args.quality} <tmp_source> -o <tmp>/{args.name}.webp")
        return 0

    if shutil.which("llm") is None:
        die(3, "找不到 llm 命令，请先安装并配置")
    if shutil.which("cwebp") is None:
        die(3, "找不到 cwebp 命令，请先安装 webp 工具链")

    with tempfile.TemporaryDirectory(prefix="gen_image_") as tmp:
        tmp_dir = Path(tmp)
        expected = tmp_dir / f"{args.name}.png"
        tmp_webp = tmp_dir / f"{args.name}.webp"

        # 1. 在临时目录调用 llm img 出图
        cmd = [
            "llm", "img", prompt,
            "-m", args.model,
            "-p", args.provider,
            "--size", f"{width}x{height}",
            "-o", str(expected),
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=args.timeout)
        except subprocess.TimeoutExpired:
            die(3, f"llm img 生成超时（超过 {args.timeout} 秒）")
        except OSError as exc:
            die(3, f"调用 llm 失败: {exc}")

        if result.returncode != 0:
            die(3, f"llm img 生成失败（退出码 {result.returncode}）\n{(result.stderr or result.stdout).strip()}")

        # 2. 定位生成的原始图片（只会在干净的临时目录中查找）
        if expected.is_file():
            source = expected
        else:
            candidates = [
                p for p in tmp_dir.rglob("*")
                if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
            ]
            if not candidates:
                die(3, f"未找到生成后的图片文件\n{(result.stdout or '').strip()}")
            source = max(candidates, key=lambda p: p.stat().st_mtime)

        # 3. 校验真实尺寸
        actual = image_size(source)
        if actual is None:
            die(3, f"无法识别图片格式: {source.name}")
        if actual != (width, height):
            die(3, f"模型返回尺寸为 {actual[0]}x{actual[1]}，与要求的 {width}x{height} 不一致")

        # 4. 如需保留原图，先落盘到目标目录（避免后续转换失败白费生成额度）
        kept_path = None
        if args.keep_original:
            image_dir.mkdir(parents=True, exist_ok=True)
            suffix = source.suffix.lower()
            orig_name = f"{args.name}.orig.webp" if suffix == ".webp" else f"{args.name}{suffix}"
            kept_path = image_dir / orig_name
            shutil.copy2(source, kept_path)

        # 5. 在临时目录转 WebP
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
                detail += "\n（临时产物已自动清理；如需保留原图排查，请加 --keep-original）"
            die(3, f"cwebp 转换失败（退出码 {convert.returncode}）\n{detail}")

        # 6. 全部成功后再写入目标位置
        image_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(tmp_webp), str(target))

    # 7. 输出结果
    rel_target = target.relative_to(root).as_posix()
    web_rel = rel_target[len("static/"):]
    size_kb = target.stat().st_size / 1024
    print(f"已生成: {rel_target} ({width}x{height}, {size_kb:.1f} KB)")
    if kept_path:
        print(f"已保留原图: {kept_path.relative_to(root).as_posix()}")

    if args.cover:
        alt = args.alt or "封面"
        print("\nfront matter 片段:")
        print("cover:")
        print(f'  image: "{web_rel}"')
        print(f'  alt: "{alt}"')
        print("  hidden: false")
    else:
        alt = args.alt or ""
        print("\n正文引用:")
        print(f"![{alt}]({web_rel})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
