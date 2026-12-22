---
author: "路边的阿不"
title: Unlimited SVG 上手：在 Apple Silicon 上把图片转成 SVG
slug: unlimited-svg-quickstart
description: 在 Apple Silicon 上跑通 Unlimited SVG：下载 baidu/Unlimited-SVG 的三个模型文件，安装 unlimited-svg 命令，用一条命令或浏览器里的 Web Studio 把位图转成可编辑的 SVG。
date: 2026-12-22 15:32:03
draft: false
ShowToc: true
TocOpen: true
tags:
  - LLM推理
  - 图像生成
  - Rust
  - CLI
categories:
  - AI入局
---

![三个黑色数据块推入一台金属引擎，右侧吐出一条印着几何形状的米色纸带](imgs/posts/2026-12-22-unlimited-svg-quickstart/hero.webp)

一条命令，一张 PNG 变成可编辑的 SVG。整个过程在本机完成，不用装 Python，不用装 PyTorch，也不调任何在线接口。

这张对比图是项目自带样例 `prism-icon.png` 的原图和转换结果，左边是位图，右边是 SVG 渲染出来的样子：

![左：原始 PNG 图标；右：生成的 SVG 渲染结果，渐变和分组保留，投影丢失](imgs/posts/2026-12-22-unlimited-svg-quickstart/compare-prism.webp)

渐变、分组和轮廓都还在，原图那层柔和投影没被画出来——模型只重画它认得出的几何形状。

## 准备什么

| 项目 | 要求 |
| --- | --- |
| 硬件 | Apple Silicon Mac（M1 到 M5 都行），Intel Mac 跑不了 |
| 系统 | 较新的 macOS（需要 Metal 4 运行时；M1–M4 芯片会自动走 Metal 3.2 的计算路径） |
| 磁盘 | 模型约 6.7 GB，程序约 16 MB |
| 网络 | 只在下载模型和程序时需要，之后可以完全离线 |

## 第 1 步：下载三个模型文件

模型是百度发布的 [baidu/Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG)，一个把图片重画成 SVG 的多模态模型。仓库里的文件不少，但这个程序只读其中三个：

| 文件 | 大小 | 作用 |
| --- | --- | --- |
| `config.json` | 几 KB | 模型的规格说明：层数、维度、专家数量 |
| `tokenizer.json` | 10 MB | 词表和分词规则，决定文本怎么切、怎么还原 |
| `model-00001-of-000001.safetensors` | 6.7 GB | 全部模型权重的数值 |

仓库里那些 `.py` 文件是给官方 Python 推理脚本用的，我们这次不需要。三个文件放进同一个目录就够了。

国外用户从 Hugging Face 下，国内用户从魔搭社区下，两边内容一致：

```bash
# Hugging Face
hf download baidu/Unlimited-SVG \
  config.json tokenizer.json model-00001-of-000001.safetensors \
  --local-dir ~/models/Unlimited-SVG
```

```bash
# 魔搭社区
modelscope download --model baidu/Unlimited-SVG \
  config.json tokenizer.json model-00001-of-000001.safetensors \
  --local_dir ~/models/Unlimited-SVG
```

两条命令用的是各自的官方客户端，都不装也行，打开模型页的文件列表逐个点下载，一样能拿到那三个文件。模型页地址分别是 `huggingface.co/baidu/Unlimited-SVG` 和 `modelscope.cn/models/baidu/Unlimited-SVG`。

下载完确认一下：

```bash
ls -lh ~/models/Unlimited-SVG
```

```text
-rw-r--r--  1 you  staff   2.8K  config.json
-rw-r--r--  1 you  staff   6.2G  model-00001-of-000001.safetensors
-rw-r--r--  1 you  staff    10M  tokenizer.json
```

两个源不要混着下，慢是次要的，版本对不上会在加载时报权重形状不匹配。

## 第 2 步：安装 unlimited-svg

这次使用的引擎叫 [unlimited-svg-rs](https://github.com/tyrchen/unlimited-svg-rs)，是一个 CLI 工具，作者是 Tyr Chen。macOS 上直接下载预编译包：

```bash
curl -fsSL https://github.com/tyrchen/unlimited-svg-rs/releases/latest/download/unlimited-svg-v0.1.0-aarch64-apple-darwin.tar.gz \
  | tar -xz -C /usr/local/bin
```

也可以 `cargo install unlimited-svg-cli`，但那需要本机装好 Xcode 的 Metal 工具链，比下载预编译包麻烦。

确认装好了：

```bash
unlimited-svg --version
```

```text
unlimited-svg 0.1.0
```

## 第 3 步：看一眼环境

第一次跑之前先让程序自检：

```bash
unlimited-svg --model ~/models/Unlimited-SVG doctor
```

```text
Apple Metal 4 Runtime: OK
  Device:            Apple M1 Pro
  Recommended VRAM:  25.0 GiB
  Embedded Metallib: 193 KB
  HF Cache Dir:      /Users/you/.cache/huggingface/hub
  Cached Model:      not yet cached (will auto-download `~/models/Unlimited-SVG` on first run)
```

前四行是环境和程序本身：能拿到 GPU、显存建议上限、内嵌的计算着色器大小、默认缓存目录。最后一行只在没传 `--model`、需要从 Hugging Face 缓存里找模型时才有意义，指向本地目录时它照样会打印 `not yet cached`，可以忽略。

`doctor` 不加载权重，跑完几秒就返回。

## 第 4 步：把一张图转成 SVG

核心就一条命令：

```bash
unlimited-svg --model ~/models/Unlimited-SVG --precision q4 \
  trace input.png -o output.svg
```

`--model` 指向刚才那个目录，`--precision q4` 用 4 位量化加载权重，`trace` 是子命令，`-o` 指定输出文件。`--model` 和 `--precision` 也可以写在子命令后面，路径换成你自己的就行。

拿样例图实际跑一遍：

```bash
unlimited-svg --model ~/models/Unlimited-SVG --precision q4 \
  trace samples/prism-icon.png -o prism-icon.svg
```

```text
vision 31454 ms · prefill 1896 ms · decoding…
  tokens:   32 · 116.8 tok/s
  …
  tokens: 1888 · 117.3 tok/s
Wrote prism-icon.svg (5.1 KB, 77 elements) in 49.48s (1891 tokens @ 117.2 tok/s, q4)
```

开始解码之前会先打印视觉编码和 Prefill 的耗时，之后每 32 个 Token 刷一行解码速度。这台 M1 Pro 上，一张 1024×1024 的图标大约 50 秒出结果，解码速度 117 tok/s。项目官方在 M5 Pro 上测到的 Q4 解码是 270 tok/s，新一代芯片的差距主要在这里。

输出的 SVG 就是普通文本，用浏览器、编辑器或者设计工具都能打开：

```text
<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
  <defs>
    <linearGradient id="panel" x1="0" y1="0" x2="0.15" y2="1">
      <stop offset="0" stop-color="#2b2b68"/>
      ...
```

整张图由 7 个渐变、若干分组和几十个 `<path>` 拼成，改颜色、挪位置、转成别的尺寸都是矢量编辑的常规操作，不涉及模型。

## 第 5 步：在浏览器里用

不想敲命令，可以起一个内嵌的 Web Studio：

```bash
unlimited-svg --model ~/models/Unlimited-SVG serve --precision q4 --open
```

浏览器会自动打开 `http://127.0.0.1:8787`：

![Unlimited-SVG Studio：左侧是样例与参数，右侧是原图与 SVG 的分割对比，底部显示本次解码统计](imgs/posts/2026-12-22-unlimited-svg-quickstart/studio.webp)

界面里内置四个样例，也可以拖入、粘贴自己的图片。中间是原图和 SVG 的分割对比滑块，能切到只显示矢量或用源码模式看生成的 XML。左边的温度和最大 Token 数就是命令行里的参数，右下角滚动显示每次转换的元素数、大小和耗时。转换记录存在本地 SQLite 里，关掉页面再打开还在。

## 参数怎么选

| 参数 | 常用取值 | 影响 |
| --- | --- | --- |
| `--precision` | `q4` / `q8` / `bf16` | 解码器的加载精度。Q4 约 3.8 GiB 显存，最快；BF16 约 7.3 GiB，细节最多。视觉编码器始终是 BF16 |
| `--temperature` | 图标和图表用 `0`，照片用 `0.5`–`0.8` | 0 是贪心解码，结果可复现；调高会引入随机笔触，也可能把线条画歪 |
| `--max-tokens` | 默认 `16384` | 单次生成的上限。复杂插画可能不够用 |
| `--max-seq-len` | 默认 `18432` | KV 缓存的预分配长度，改大更吃显存 |
| `--json` | 开关 | 把完整指标和 SVG 一起输出成 JSON，方便脚本处理 |
| `--port` / `--host` / `--db` | `serve` 专用 | 换端口、允许局域网访问、指定历史数据库位置 |

日常用 `--precision q4` 就够。只有在需要逐像素对齐参考结果、或者图片里有大量细小文字和线条时，才切回 `bf16` 看差异。

## 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| `missing required model file 'tokenizer.json'` | 三个文件没放齐，或者 `--model` 指到了上一级目录。用 `ls` 确认目录里正好有那三个文件 |
| 启动就报 Metal 设备初始化失败 | 不在 Apple Silicon 上，或者系统版本太旧。换机器或升级系统 |
| 显存告警、被系统杀掉 | 换成 `--precision q4`；同时别开占显存的其他程序，BF16 需要约 7.3 GiB |
| 生成的 SVG 不完整，或者中途停住 | 图片太复杂撞上 `--max-tokens`，可以调大；如果提示上下文溢出，说明超过了 18432 个位置，这张图不适合拆成一张 SVG |
| 下载模型很慢 | 国内直接用魔搭；走 Hugging Face 时可以设 `HF_ENDPOINT` 指向镜像，程序支持断点续传 |
| 转出来的图不像原图 | 自然照片、写实人像本来就不是它的目标。图标、插画、架构图、几何海报这类形状清晰、颜色有限的图，效果最好 |

## 最后

这套东西的适用范围很窄：只有 Apple Silicon 能跑，只服务 `baidu/Unlimited-SVG` 这一个模型，换模型得改代码。换来的是十几 MB 的二进制、一条命令、离线可用，以及不装 Python 环境的清爽。

至于三个文件为什么能变成一个推理引擎、这 49 秒里 GPU 到底在算什么，是下一篇的内容：[三个模型文件如何变成一个 SVG 推理引擎](/posts/2026/12/three-model-files-to-svg-engine/)。

相关链接：

- [项目主页](https://tyrchen.github.io/unlimited-svg-rs/)
- [unlimited-svg-rs 仓库](https://github.com/tyrchen/unlimited-svg-rs)
- [crates.io](https://crates.io/crates/unlimited-svg)
- [baidu/Unlimited-SVG 模型（Hugging Face）](https://huggingface.co/baidu/Unlimited-SVG)
- [baidu/Unlimited-SVG 模型（魔搭）](https://modelscope.cn/models/baidu/Unlimited-SVG)

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
