---
author: "路边的阿不"
title: 推测解码：性能调优——接受率高，为什么不一定更快？
slug: speculative-decoding-performance-tuning
description: 接受率高不等于推测解码更快。本文从草稿与验证成本、并发负载、延迟指标和基准设计出发，说明如何选择并验证推测解码方案。
date: 2026-12-10 08:29:55
draft: false
ShowToc: true
TocOpen: true
tags:
  - 推测解码
  - LLM推理
  - LLM
  - Agents
categories:
  - AI入局
---

![推测解码性能调优：生成、验证与测量](imgs/posts/2026-12-10-speculative-decoding-performance-tuning/hero.webp)

推测解码的接受率很高，为什么实际生成速度可能没有变化？因为接受率只回答了“猜中的候选占多少”，没有回答“为了这些候选花了多少时间”。

第一篇已经说明了推测解码的基本验证过程。把它放进真实服务，还要算草稿生成、目标模型验证、KV Cache、调度和并发竞争的成本。本文讨论的重点不是把某个参数调到最大，而是**如何选出值得测试的方案，并用正确指标判断它有没有用**。

## 接受率不是加速比

每轮草稿都要先生成，再由目标模型验证。粗略看，推测解码每轮的代价包括：

`草稿生成耗时 + 目标模型验证耗时 + 调度与显存开销`

若草稿模型很轻、目标模型验证一遍能接受多个 Token，解码轮数就可能减少。若草稿模型太慢、候选经常被拒，或者验证阶段额外计算太多，接受率即使不错，总耗时也可能更高。

这也是为什么[Draft Model]({{< ref "/posts/2026/2026-12-08-draft-model-speculative-decoding.md" >}})、[MTP]({{< ref "/posts/2026/2026-12-10-mtp-speculative-decoding.md" >}})和[EAGLE]({{< ref "/posts/2026/2026-12-10-eagle-speculative-decoding.md" >}})不能只比接受率：它们的草稿生成方式和额外资源占用不同。[N-gram]({{< ref "/posts/2026/2026-12-07-ngram-speculative-decoding.md" >}})不需要加载草稿模型，但匹配开销和可复用模式取决于输入；[Suffix Decoding]({{< ref "/posts/2026/2026-12-08-suffix-decoding.md" >}})能利用已完成请求的回答，效果也会随历史内容变化。

## 并发会改变最合适的配置

低并发时，GPU 可能受显存带宽限制，额外的草稿计算有机会与目标模型验证并行；并发升高后，草稿 Token 会占用更多计算和显存，验证批次也变大。此时，同一套推测长度可能从有收益变成拖慢吞吐。

vLLM 文档因此把推测解码定位在中低 QPS、受显存带宽影响的工作负载上，并指出不同并发下最佳推测长度可能不同。这里讲的是测量前的判断方向，不是“低并发一定快、高并发一定慢”的定律。模型大小、量化、注意力后端、任务和批处理策略都会改变结果。

| 路线 | 草稿从哪里来 | 可以优先测试的情况 | 需要额外核对 |
| --- | --- | --- | --- |
| N-gram | 当前请求里的重复 Token | 代码或结构化文本有局部重复 | 匹配窗口、搜索开销 |
| Suffix Decoding | 以前请求的回答 | Agent 或相似请求会复用历史 | 历史隔离、内存与检索成本 |
| Draft Model | 独立小模型 | 有合适且足够轻的配对模型 | 权重、KV Cache、并发占用 |
| MTP | 目标模型的原生预测模块 | 模型和引擎明确支持 | 模型家族、推理版本、预测深度 |
| EAGLE | 专用草稿器与目标模型特征 | 能取得匹配的草稿检查点 | 特征兼容、草稿成本、树结构 |

这些是测试起点，不是固定排名。方法细节分别见[N-gram 篇]({{< ref "/posts/2026/2026-12-07-ngram-speculative-decoding.md" >}})、[Suffix Decoding 篇]({{< ref "/posts/2026/2026-12-08-suffix-decoding.md" >}})、[MTP 篇]({{< ref "/posts/2026/2026-12-10-mtp-speculative-decoding.md" >}})和[EAGLE 篇]({{< ref "/posts/2026/2026-12-10-eagle-speculative-decoding.md" >}})。

### 再按工作负载和设备筛选

| 场景 | 可以先测 | 为什么 |
| --- | --- | --- |
| 代码补全 | N-gram、Draft Model | 当前上下文可能已有相似代码片段，也可测试通用草稿模型 |
| Agent 工具循环 | Suffix Decoding、N-gram | 相似请求可能重复工具输出或历史回答 |
| 普通聊天、长文本生成 | MTP、EAGLE、Draft Model | 根据模型是否原生支持、是否有匹配草稿器来筛选 |
| 本地设备 | N-gram、已验证的原生模块 | 避免为了推测解码再加载过大的草稿模型 |

设备也只决定候选范围，不决定最终赢家。NVIDIA GPU 上可以从 vLLM 或 SGLang 的模型支持矩阵开始；Apple Silicon 或 CPU 则要分别核对 MLX-LM、llama.cpp 的算法与模型支持。多 GPU 部署还需把目标模型和草稿器间的通信、并行切分与额外显存纳入测试。**一个引擎能加载模型，不等于它能调用该模型的 MTP 或 EAGLE 路径。**

## 怎么调推测长度

`num_speculative_tokens` 表示一轮最多提出多少个草稿 Token。调大它，单轮有机会接受得更多，但需要生成和验证更长的候选；较远的位置也更容易被拒绝。因而最优值取决于草稿器、目标模型、任务和并发。

建议从引擎推荐值或较小深度开始，再按固定测试矩阵逐步增加。每个值都要同时记录：

- **候选利用情况**：接受率、平均接受长度、实际提出和实际验证的草稿 Token 数。
- **用户体验**：TTFT、TPOT、ITL 的分布，而不只是平均值。
- **服务能力**：请求吞吐、输出 Token 吞吐、峰值显存和并发下的失败率。

不要只看“平均接受长度变高了”就继续加深。如果吞吐没有增加，或高分位延迟和显存压力变差，就没有理由保留更大的推测长度。

## 固定长度之外：自适应推测

固定长度会对每个请求提出同样多的候选，但不同上下文的接受概率并不一样。自适应验证会根据每个位置的预测接受概率和验证成本，选择当前值得验证的草稿位置。

要把两类“动态”区分开：

| 方法 | 每一步改变什么 | 适合解决的问题 |
| --- | --- | --- |
| Dynamic Speculative Decoding | 按并发区间切换预设的推测长度 `K` | 同一服务的并发在不同区间变化 |
| Adaptive Verification | 根据候选存活概率和验证成本，动态选择要验证的位置 | 同一批请求里各候选的可信度不同 |

vLLM 的 `enable_adaptive_verification` 能用于文档列出的若干模型草稿器和 Suffix Decoding。它通过启动时测得的成本曲线与在线接受率估计，决定每一步验证多少候选；**不是只把 `num_speculative_tokens` 自动设成一个永久固定的“最佳值”**。当前文档还列出明确限制：需要完整 CUDA Graph，不支持 `--enforce-eager`、LoRA 和流水线并行；可用注意力后端也受约束。部署前要核对所用 vLLM 版本的限制。

自适应策略也不能替代基准测试。它依赖的接受率估计和成本曲线仍与模型、负载、上下文长度有关；如果生产流量与启动时或压测时的条件差异很大，应重新评估。

## 建立可比较的测试

先固定会影响结果的变量：目标模型及量化方式、草稿模型或模块、推理引擎版本、GPU、输入与输出长度、采样参数、并发、KV Cache 配置，以及前缀缓存是否命中。

每个方案至少跑两组：

1. **单请求延迟组**：用于看低并发下每个请求的生成体验。
2. **并发吞吐组**：逐步增加并发，直到达到服务目标或资源边界。

并发档位应来自服务实际负载，例如单请求、常见并发和高峰并发，而不是为了得到漂亮结果随意挑选。

所有方案用相同 Prompt、输出长度和采样设置，先完成预热，再重复测量。普通解码必须作为基线。若每个方案都单独挑了最有利的 Prompt 或缓存状态，结果就不可比较。

测试数据也会影响接受率。vLLM 的 Benchmark CLI 提供 Spec-Bench 和 SPEED-Bench：Spec-Bench 涵盖写作、角色扮演、推理、数学、代码、摘要等类别；SPEED-Bench 另有用于接受率分析的 Qualitative split，以及用于吞吐测试的 Throughput splits。两者目的不完全相同，不能拿某一套数据的接受率代替线上性能。人工构造的重复 Prompt 可以用于诊断 N-gram 或 Suffix 的行为，但不能代表一般业务。

在推理配置不变的前提下，再用实际业务 Prompt 做一轮回归。若线上包含工具调用或 Agent 循环，样本应保留真实的请求序列和历史复用情况，而不是只截取单轮问答。

## 指标怎么读

vLLM 将几种容易混淆的接受指标区分开：

- **草稿接受率**：被目标模型接受的草稿 Token 数，除以提出的草稿 Token 数。
- **平均接受长度**：每轮验证平均输出多少 Token，包含总会产生的额外 Token。

接受率和平均接受长度有关，但不是同一个数；不同推测深度下，平均接受长度会变化。若使用 `--per-request-spec-decode-metrics summary`，vLLM 可以在响应中提供逐请求数据；当前文档将此功能标为 experimental，并说明只对 `n == 1` 的单序列请求返回。聚合服务指标与逐请求指标适合回答不同问题。

延迟指标也要看定义。TTFT 是发出请求到收到第一个流式输出的时间。TPOT 按请求把首 Token 之后的总生成时间平均到每个输出 Token；ITL 则记录相邻流式输出之间的时间差。推测解码可能一次流式输出多个已接受 Token：这些 Token 不会在 ITL 里额外产生“零间隔”样本，但会进入 TPOT 的分母。因此，推测解码下 ITL 和 TPOT 可能明显不同，比较时应同时检查测量点和公式。

如果接受率提高而 TPS 没提高，检查草稿计算与目标验证的总成本；如果 ITL 降低但吞吐变差，检查请求批次、显存和调度；如果单请求有收益、并发时没有，说明额外草稿工作可能已开始争用资源。

## 上线前还要检查什么

- **显存与并发**：把草稿权重、目标模型 KV Cache、草稿 KV Cache 和运行时缓冲一起纳入预算。
- **流量形态**：压测的输入长度、输出长度、并发分布和真实请求保持接近。
- **结构化输出**：JSON、Grammar 和工具调用会限制合法 Token，草稿可接受范围可能改变。
- **历史复用边界**：Suffix Decoding 使用历史回答时，要验证租户隔离、数据保留策略和可复用范围。
- **版本配对**：记录目标模型、草稿检查点、引擎和 CUDA/注意力后端版本，升级后重新跑基线。

选择方法可以从原生支持开始，但最终仍要回到数据：

```mermaid
%%{init: {"theme":"base","wrap":true,"themeVariables":{"fontSize":"14px","textColor":"#334155","primaryColor":"#eff6ff","primaryBorderColor":"#3b82f6","primaryTextColor":"#1e3a8a","lineColor":"#94a3b8"}}}%%
flowchart TD
    base["先测普通解码"] --> mtp{"目标模型支持 MTP？"}
    mtp -->|是| testMtp["测试 MTP"]
    mtp -->|否| eagle{"有匹配的 EAGLE 草稿？"}
    eagle -->|是| testEagle["测试 EAGLE"]
    eagle -->|否| repeat{"请求里有可复用重复？"}
    repeat -->|是| match["测试 N-gram 或 Suffix"]
    repeat -->|否| draft{"有合适的小模型？"}
    draft -->|是| testDraft["测试 Draft Model"]
    draft -->|否| keep["保留普通解码基线"]
```

这张图给的是测试顺序，不代表 MTP 或 EAGLE 在所有硬件上都优先。对比时要以相同流量下的延迟、吞吐和资源占用为准。

> 推测解码要优化的不是“猜中多少”，而是“每单位时间、显存和计算资源能交付多少有效输出”。

## 参考资料

- [vLLM：Speculative Decoding](https://docs.vllm.ai/en/stable/features/speculative_decoding/)：方法概览与场景选择。
- [vLLM：Dynamic Speculative Decoding](https://docs.vllm.ai/en/stable/features/speculative_decoding/dynamic_speculative_decoding/)：按并发区间设置推测长度。
- [vLLM：Adaptive Verification](https://docs.vllm.ai/en/stable/features/speculative_decoding/adaptive_verification/)：自适应验证的估计方法、配置和限制。
- [vLLM：Per-Request Acceptance Metrics](https://docs.vllm.ai/en/stable/features/speculative_decoding/acceptance_metrics/)：接受率、平均接受长度和逐请求指标。
- [vLLM：Benchmark CLI](https://docs.vllm.ai/en/stable/benchmarking/cli/)：Spec-Bench、SPEED-Bench 和延迟指标定义。
- [SPEED-Bench: A Unified and Diverse Benchmark for Speculative Decoding（ICML 2026）](https://arxiv.org/abs/2604.09557)：面向语义多样性与不同服务负载的推测解码评测集。
- [Spec-Bench 数据集](https://github.com/hemingkx/Spec-Bench)：多任务类别的推测解码评测数据。

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
