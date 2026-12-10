---
author: "路边的阿不"
title: 推测解码：LLM 推理加速的基本原理
slug: speculative-decoding-llm-inference-acceleration
description: ""
date: 2026-11-25 16:43:39
draft: false
ShowToc: true
TocOpen: true
tags:
  - 推测解码
  - LLM推理
  - Agents
  - LLM
categories:
  - AI入局
---

![推测解码示意：小模型生成候选，目标模型并行验证，接受前两个并修正第三个](imgs/posts/2026-11-25-speculative-decoding-llm-inference-acceleration/hero.webp)

逐个生成 Token 时，下一步必须等上一步的结果出来。对单条请求来说，这让解码天然带有串行等待；在小批量、受显存带宽限制的场景里，模型还可能花不少时间搬运权重，而不是充分利用计算能力。具体瓶颈因模型、批量和硬件而异，单看“GPU 利用率”无法判断原因。

> 推测解码的办法不是让目标模型少算，而是先准备一串候选，再让它并行检查；候选越常被接受，目标模型每次检查就越能推进生成。

## 一轮推测解码怎样工作

普通解码每次只问目标模型：“下一个 Token 是什么？”推测解码先让一个成本较低的草稿生成器提出多个候选，再把候选接成一段交给目标模型检查。草稿生成器可以是小模型，也可以是检索器或专门训练的预测模块。

目标模型沿着候选序列计算各个位置的结果。它会从左向右检查：前面的候选若符合目标模型的规则，就保留；第一个不符合的位置由目标模型给出替代 Token，后续候选则因上下文已经改变而作废。若所有候选都通过，目标模型还能顺便产出下一个 Token。

![推测解码一轮流程：草稿器提出候选，目标模型批量检查，保留通过的前缀或修正首个不匹配位置，再开始下一轮](imgs/posts/2026-11-25-speculative-decoding-llm-inference-acceleration/speculative-loop.svg)

以贪心解码为例，草稿器提出 `sat on the mat`。目标模型同意前两个 Token，却在第三个位置更倾向 `a`，这一轮就保留 `sat on`、改为 `a`，并丢弃后面的 `the mat`：

![贪心验证示意：保留 sat 和 on，在第三个位置用目标模型的 a 替换 the，后续候选作废](imgs/posts/2026-11-25-speculative-decoding-llm-inference-acceleration/speculation-round-partial.svg)

如果目标模型认可全部四个候选，它还会在下一个位置多给出一个 Token。这个额外结果常称为 **bonus token**：

![贪心验证示意：目标模型接受 sat on the mat，并额外给出句号作为 bonus token](imgs/posts/2026-11-25-speculative-decoding-llm-inference-acceleration/speculation-round-all-accepted.svg)

因此，“每轮提议 4 个 Token”不代表每轮只前进 4 个：遇到分歧时，前进的是已接受的前缀加上修正 Token；全部通过时，还会多前进一个 bonus token。并行检查能否省时，取决于草稿生成和目标模型验证的成本。

## 采样时怎样保证输出分布不变

贪心解码时，逐位置比较目标模型选出的最高分 Token 即可。随机采样则不能只判断候选是否和目标模型的某个单次抽样相同，否则会改变最终概率分布。标准做法是拒绝采样：候选按草稿分布提出，再根据目标分布与草稿分布的比例决定接受或拒绝。

设目标模型在某位置给两个 Token 的概率分别为 `p(A)=0.8`、`p(B)=0.2`，草稿器给出 `q(A)=0.5`、`q(B)=0.5`。若草稿提出 A，它会被接受；若提出 B，接受概率是 `0.2 / 0.5 = 0.4`。B 被拒绝时，从目标模型多出来的概率质量中补抽；这里补抽结果只能是 A。最终 A 的概率是 `0.5 + 0.5 × 0.6 = 0.8`，B 的概率是 `0.5 × 0.4 = 0.2`，与目标模型原来的分布一致。

一般情况下，候选 `x` 的接受概率为 `min(1, p(x)/q(x))`；若拒绝，则从残差分布 `max(0, p-q)` 归一化后采样。这样，草稿器可以改变“先试哪些候选”，却不会改变目标模型最终定义的采样分布。这个思路由 [Leviathan 等人的论文](https://arxiv.org/abs/2211.17192)和 [Chen 等人的论文](https://arxiv.org/abs/2302.01318)分别提出。

这里的“无损”指输出服从同一个目标分布，不表示两次随机生成必然逐字相同。随机数、浮点计算路径和运行配置不同，都可能让实际抽到的文本不同。

## 接受率为什么不是提速倍数

评估时常会看到两个指标：

- **草稿接受率**：草稿器提出的 Token 中，有多少被目标模型接受。
- **平均接受长度**：每轮验证平均输出多少 Token，包含 bonus token。vLLM 将它定义为 `1 + 接受的草稿 Token 总数 / 验证轮数`。

例如，100 轮中有 220 个草稿 Token 被接受，则平均接受长度是 `1 + 220/100 = 3.2`。若每轮都提出 5 个 Token，草稿接受率是 `220/500 = 0.44`。两者描述候选命中情况，不直接等于加速倍数。

还要付出提出候选、验证候选和调度的时间。一个便于理解的近似式是：

```text
提速 ≈ 平均接受长度 × 普通解码单 Token 耗时
       / (草稿总耗时 + 目标模型验证耗时 + 额外调度耗时)
```

![示意关系：接受长度增加有助于提速，但草稿开销越高，最终提速越低；曲线不是实测数据](imgs/posts/2026-11-25-speculative-decoding-llm-inference-acceleration/acceptance-vs-speedup.svg)

所以接受率相同的两种方案，可能有不同结果：一个草稿器很轻，另一个草稿器每轮耗时较长；后者即使猜得一样准，也可能抵消掉节省的目标模型调用。反过来，接受率较低也不必然意味着变慢，最终仍要测端到端延迟和吞吐。

## 草稿可以从哪里来

各类推测解码方法的共同点是“提出候选，再由目标模型验证”，差别在于候选来源。vLLM 文档把模型草稿方法列为较适合降低延迟的路线，把 N-gram 和 Suffix Decoding 列为不需要额外草稿模型、收益通常较温和的路线；这只是选择起点，实际表现仍由模型、硬件和请求负载决定。

| 方法 | 候选从哪里来 | 额外条件 |
| --- | --- | --- |
| [N-gram](/posts/2026/12/ngram-speculative-decoding/) | 在当前 Token 历史里找重复片段 | 不需要额外模型；文本要有重复模式 |
| [Draft Model](/posts/2026/12/draft-model-speculative-decoding/) | 用较小的自回归模型逐个提出候选 | 需要单独的草稿模型 |
| [Suffix Decoding](/posts/2026/12/suffix-decoding/) | 匹配当前请求及已完成请求的历史回答 | 需要维护可供匹配的回答语料 |
| [MTP](/posts/2026/12/mtp-speculative-decoding/) | 由目标模型原生的多 Token 预测能力提出 | 目标模型和推理引擎需要支持相应实现 |
| [EAGLE](/posts/2026/12/eagle-speculative-decoding/) | 小型草稿网络利用目标模型的隐藏状态 | 需要适配目标模型的草稿模块 |

MTP 和 EAGLE 都会用到额外预测能力，但来源不同：MTP 借助目标模型原生的多 Token 预测能力；EAGLE 则需要与目标模型配套、利用其隐藏状态的草稿网络。能否使用某条路线，要看具体模型与引擎的支持情况。

## 哪些负载值得测试

vLLM 将推测解码的主要适用范围描述为中低 QPS、受显存带宽限制的负载，目标是降低 Token 间延迟。代码改写、固定格式的工具调用等任务有时会重复上下文中的结构，草稿更容易提出相似候选；开放式创作则未必有足够重复。它们都是待验证的假设，不是对某类任务的性能保证。

并发上升后，GPU 可能不再受显存带宽限制，而更受计算量或调度影响。此时验证额外候选也要消耗计算资源，推测解码未必提升吞吐，甚至可能更慢。建议用相同模型、采样参数、硬件和请求集对比普通解码，并记录 Token 间延迟、生成吞吐、接受长度和显存占用。具体的测量方法与取舍见[性能调优篇](/posts/2026/12/speculative-decoding-performance-tuning/)。

> 推测解码的价值不在于“猜得准”这一个指标，而在于它省下的目标模型串行等待，是否大于提出和验证候选的额外成本。

参考：[Fast Inference from Transformers via Speculative Decoding](https://arxiv.org/abs/2211.17192)、[Accelerating Large Language Model Decoding with Speculative Sampling](https://arxiv.org/abs/2302.01318)、[vLLM Speculative Decoding](https://docs.vllm.ai/en/stable/features/speculative_decoding/)、[vLLM Draft Models](https://docs.vllm.ai/en/stable/features/speculative_decoding/draft_model/)、[vLLM EAGLE](https://docs.vllm.ai/en/stable/features/speculative_decoding/eagle/)、[vLLM MTP](https://docs.vllm.ai/en/stable/features/speculative_decoding/mtp/)、[vLLM Suffix Decoding](https://docs.vllm.ai/en/stable/features/speculative_decoding/suffix/)、[vLLM 接受率指标说明](https://docs.vllm.ai/en/stable/features/speculative_decoding/acceptance_metrics/)。

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
