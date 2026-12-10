---
author: "路边的阿不"
title: 推测解码：Draft Model——大小模型如何协作生成
slug: draft-model-speculative-decoding
description: ""
date: 2026-12-08 16:32:00
draft: false
ShowToc: true
TocOpen: true
tags:
  - 推测解码
  - Draft Model
  - LLM推理
  - LLM
categories:
  - AI入局
---

![小机器人提出候选 Token，大机器人同时扫描验证并替换错误候选](imgs/posts/2026-12-08-draft-model-speculative-decoding/hero.webp)

同一个模型家族通常有大有小。让 32B 模型生成内容时，能不能让 0.6B 模型先猜一段，再交给大模型检查？

这就是 Draft Model（草稿模型）的做法：小模型先猜几个 Token，目标模型（负责最终生成的模型）一次检查；猜对的留下，猜错的位置由目标模型改写。它是推测解码最直接的形式，也能帮助理解 EAGLE、MTP 等后续方案。

## 小模型凭什么帮上忙

生成一个 Token 时，大模型通常要从显存读取模型权重。如果生成速度受显存带宽限制，模型的计算单元就可能没有充分利用。同一家族的小模型权重少得多，单步生成通常更快；它学到的语言规律与大模型相近，但预测不一定准确。

所以两者分工是：小模型负责快速提出候选，大模型负责检查候选并保证输出符合自己的判断。

![草稿模型连续猜出多个 Token，目标模型一次检查这些候选，并在末尾额外生成一个 Token](imgs/posts/2026-12-08-draft-model-speculative-decoding/draft-model-round.svg)

## Draft Model 的工作原理

流程与第一篇介绍的推测解码相同，只是用一个小模型来起草：

- **起草**：草稿模型按顺序生成候选。要猜 5 个 Token，就要连续运行 5 次；它之所以可能更快，是因为模型较小，单次运行的计算量较低。
- **检查**：目标模型把上下文和这些候选一起处理，只运行一次，就能检查候选位置，并继续预测下一个 Token。接受、拒绝以及额外 Token 的处理方式已在[第一篇]({{< ref "/posts/2026/2026-11-25-speculative-decoding-llm-inference-acceleration.md" >}})说明，这里不再重复。

草稿模型不必像目标模型一样强。它不需要独立写出高质量答案，只要经常猜中目标模型接下来会生成的 Token。因此，挑选时不能只看草稿模型自己的生成质量；更重要的是它与目标模型有多少预测重合。

## 如何选择草稿模型

挑选草稿模型，就是在预测准确度和生成速度之间找平衡。

### 规模：不是越小越好，也不是越大越好

原始论文给出一个判断条件：草稿模型单步耗时与目标模型单步耗时的比值，要低于接受率（候选中被目标模型接受的比例）。满足这个条件时，就存在一种猜测长度能带来提速。换句话说，草稿模型既要比目标模型快，也要经常猜中；只满足其中一项还不够。

![草稿模型变大时，接受率逐渐趋于饱和，单步计算耗时继续增加；需要在两者间寻找合适规模](imgs/posts/2026-12-08-draft-model-speculative-decoding/draft-model-size-tradeoff.svg)

LM Studio 文档给出过一组经验范围：7B 目标模型可搭配 1B 以内的草稿模型，14B 可搭配 3B 以内，32B 可搭配 7B 以内。草稿模型再大，通常就难以提速。这只是经验参考，不是固定规则。

原始论文使用的是同一家族的小模型。草稿模型不一定非得来自同一家族，但同家族模型通常更容易配合，也更容易猜中目标模型。无论用哪种草稿模型，目标模型都会检查候选，输出仍由目标模型决定。

### 词表和 tokenizer 要对上

草稿模型与目标模型如果使用不同的 tokenizer（把文本切分成 Token 的规则），就不能简单按 Token 位置比较候选：

- **使用同一套 tokenizer**：相同的 Token id 表示相同内容，目标模型可以逐个检查草稿。这是最简单、最稳妥的组合。
- **使用不同的 tokenizer**：同一段文本可能被切成不同的 Token 序列，位置无法直接对应。vLLM 提供 `use_heterogeneous_vocab: true`，通过“词级交集”（Token-Level Intersection）处理不同词表的候选。但目前它只支持贪心采样（每步都选概率最高的 Token），不支持概率采样；其他推理引擎也不一定提供这个选项。

因此，异构词表支持更像是特殊情况下的补救方案。条件允许时，优先选择与目标模型使用同一 tokenizer 的草稿模型。

### 显存也要算进去

草稿模型也会占用部署资源，不能只比较模型参数量：

- **模型权重**：0.6B 模型也需要占用显存，实际大小取决于权重精度。
- **KV Cache**：草稿模型也要为当前上下文保存 KV Cache（继续生成时复用的中间计算结果）；上下文越长，占用通常越多。
- **运行时内存**：CUDA Graph、中间激活，以及推理引擎为草稿模型建立的计算图都会占用资源。
- **并发空间**：草稿模型占用显存后，留给目标模型同时处理其他请求的空间会减少。

这也是为什么单用户测试有效果，不代表服务上线后吞吐量一定提高。并发请求越多，额外的显存占用越可能限制目标模型同时处理的请求数。

### 怎么找到合适的配对

不要只看参数量决定组合。用同一批真实 prompt 做对照，例如：7B 目标模型测试 0.5B 和 1.5B 草稿模型；14B 测试 0.6B 和 3B；32B 测试 0.6B、1.7B、3B 和 7B。这些只是候选组合，不是最佳配对；任务类型不同，结果也可能不同。

## 为什么 Draft Model 有时反而更慢

Draft Model 可能拖慢生成，常见原因有四种：

1. **草稿模型不够快**：如果草稿模型单步耗时接近目标模型，连续猜多个 Token 可能比直接生成还慢。
2. **候选很少被接受**：目标模型很快就会拒绝草稿。如果只接受很少的 Token，草稿模型前面做的工作就没能换来相应的提速。
3. **显存占用过多**：草稿模型的权重和 KV Cache 会占用显存，减少目标模型可以用于并发请求的空间。
4. **并发升高后计算资源不足**：低并发时，目标模型可能受显存带宽限制，草稿模型带来的额外计算尚可承受；高并发时，目标模型的计算资源已经忙满，再运行草稿模型就可能增加负担。

第 4 种情况尤其值得留意。vLLM 的 Draft Model 基准报告显示，提速主要出现在并发数为 1–4 时；并发数超过 64 后，收益基本消失；超过 128 后，速度甚至可能低于未启用推测解码时。因此，**个人单机使用的配置，不一定适合高并发服务**。

## 实战：在 vLLM 和 llama.cpp 中开启

### vLLM

```bash
vllm serve Qwen/Qwen3-32B \
  --speculative-config '{
    "method": "draft_model",
    "model": "Qwen/Qwen3-0.6B",
    "num_speculative_tokens": 5
  }'
```

| 参数 | 含义 |
| --- | --- |
| `method` | `draft_model`，表示用独立的草稿模型 |
| `model` | 草稿模型的仓库名 |
| `num_speculative_tokens` | 每轮最多猜几个 |
| `draft_tensor_parallel_size` | 草稿模型的张量并行度（切分到多张 GPU）；主模型切了多卡时可能需要 |

旧参数 `--speculative-model` 已废弃，现在应通过 `--speculative-config` 传入 JSON 配置。草稿模型通常不需要多卡并行，因此 `draft_tensor_parallel_size` 设为 1 即可；如果目标模型使用多卡，也可以让草稿模型采用相同的切分方式。

### llama.cpp

```bash
llama-server \
  -m Qwen3-32B-Q4_K_M.gguf \
  -md Qwen3-0.6B-Q8_0.gguf \
  --spec-draft-n-max 5 \
  -ngld 99 \
  -ctkd q8_0
```

| 参数 | 含义 |
| --- | --- |
| `-md` | 指定草稿模型文件 |
| `--spec-draft-n-max` | 每轮最多猜几个 |
| `-ngld` | 草稿模型放多少层进显存，`99` 相当于“全都放进去” |
| `-ctkd` / `-ctvd` | 草稿模型 KV Cache 的精度，量化后能省显存 |

llama.cpp 允许用逗号分隔多个推测解码方法，让草稿模型与不依赖草稿模型的方法同时参与。运行时会分别打印各方法的统计数据，可以据此判断哪些方法确实带来了收益。

### LM Studio 和 MLX-LM

在 LM Studio 中，打开 Power User 模式，再到侧边栏的 Speculative Decoding 选一个草稿模型。列表只显示词表兼容的模型；如果列表为空，当前模型可能没有可搭配的兼容小模型。

MLX-LM 在 Apple Silicon 上是命令行方式：

```bash
mlx_lm.generate \
  --model Qwen/Qwen3-8B \
  --draft-model <同词表的更小模型> \
  --num-draft-tokens 4
```

LM Studio 和 MLX-LM 都要求草稿模型与目标模型使用同一套词表，否则不能配对。

## 如何评估草稿模型

评估时，记录上一篇提到的接受率、平均接受长度、Token 间延迟、每秒 Token 数、显存占用和并发吞吐；再分别测量草稿模型生成 k 个候选所需的时间，以及目标模型检查一次所需的时间。

把这些指标放在一起，才能解释为什么较小的草稿模型有时比大的更快。vLLM 的基准报告中，4B 草稿模型虽然接受率更高，但单步耗时也更长，最终吞吐量反而低于 1.7B 草稿模型。

> 接受率高不代表更快，草稿模型小也不代表更准；还要看它生成候选要花多少时间。

## 草稿模型的价值在于预测能力与计算成本的平衡

Draft Model 是最直接的推测解码方案：让一个较小的模型先给出候选，再由目标模型检查。它不需要额外训练，也不要求修改目标模型架构。

代价是要额外加载一份模型权重，并为它留出显存和每轮生成候选所需的计算资源。后续方案尝试用不同方式减少这份开销：N-gram 从上下文中找已有片段，Suffix Decoding 从历史回答中找候选，MTP 使用模型自带的预测头，EAGLE 利用目标模型内部的特征。它们探索的是：**能否不额外加载一个草稿模型，也获得足够多可接受的候选？**

到这里，N-gram、Suffix Decoding 和独立草稿模型这几种路线都已介绍。接下来要看的是：模型能否利用自身结构来预测后续 Token。

参考：[Fast Inference from Transformers via Speculative Decoding（ICML 2023）](https://proceedings.mlr.press/v202/leviathan23a.html)、[vLLM Draft Models](https://docs.vllm.ai/en/latest/features/speculative_decoding/draft_model/)、[vLLM Speculators](https://docs.vllm.ai/projects/speculators/en/latest/)、[vLLM Speculative Decoding](https://docs.vllm.ai/en/latest/features/speculative_decoding/)、[llama.cpp Speculative Decoding](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md)、[LM Studio Speculative Decoding](https://github.com/lmstudio-ai/docs/blob/main/0_app/5_advanced/speculative-decoding.md)、[vLLM draft_model 基准报告](https://tomasruizt.github.io/posts/06_vllm-spec-decode/)。

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
