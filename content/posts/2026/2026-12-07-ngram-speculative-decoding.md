---
author: "路边的阿不"
title: 推测解码：N-gram——从历史 Token 里找候选
slug: ngram-speculative-decoding
description: ""
date: 2026-12-07 17:13:04
draft: false
ShowToc: true
TocOpen: true
tags:
  - 推测解码
  - N-gram
  - LLM推理
  - llama.cpp
categories:
  - AI入局
---

![N-gram 推测解码示意：匹配历史 Token 片段，复制其后续内容交给目标模型验证](imgs/posts/2026-12-07-ngram-speculative-decoding/hero.webp)

让模型改写代码时，有时会再次写出已经出现过的结构：循环、字段名、错误处理或固定格式的工具参数。普通解码仍会逐个生成这些 Token；N-gram 推测解码则尝试从当前 Token 历史里找相同片段，把它后面的 Token 当候选交给目标模型检查。

它不需要单独的草稿模型，也不理解代码含义。上一篇介绍了推测解码的通用验证过程；N-gram 只是把“候选从哪里来”换成了历史检索。

## 它查找的是 Token 片段，不是词语

N-gram 这个名字容易让人想到传统的 N-gram 语言模型。传统模型统计“某段序列之后，各个 Token 出现的概率”；这里讨论的检索式 N-gram，则是拿当前结尾的一段 Token 去历史中找完全相同的片段，再复制它后面的候选。

下面用代码说明这个过程。方括号里的内容只是为了讲解而划分的示意 Token，不代表某个实际 tokenizer 一定会这样切分：

```text
历史： [total] [+=] [item] [.] [price] [换行] [return] ...
当前： [total] [+=] [item] [.]
```

如果当前末尾的 `[+=] [item] [.]` 在历史里出现过，检索器就可以把其后面的 `[price] [换行] [return] ...` 作为草稿。它不判断 `item.price` 是否符合代码语义；只要片段重复，就提出候选。

![检索式 N-gram 示意：把当前结尾的 Token 片段与历史片段对齐，复制匹配位置之后的内容作为候选；Token 切分仅供说明](imgs/posts/2026-12-07-ngram-speculative-decoding/ngram-draft-from-history.svg)

候选是否保留，仍由目标模型决定。它可以接受一段前缀，在第一个分歧位置改用自己的 Token，并丢弃后续候选；这些规则和[推测解码基础篇](/posts/2026/11/speculative-decoding-llm-inference-acceleration/)相同。

## N、M、K 是解释用的记号

为了描述这个过程，可以把三个长度分别记作 N、M、K：

| 记号 | 含义 | 作用 |
| --- | --- | --- |
| N | 用来查找的 Token 片段长度 | 太短时更容易匹配到不相关片段；太长时更难找到重复 |
| M | 命中后提出的候选长度 | 候选越长，单轮可能推进得越多；但后续位置也可能更早被拒绝 |
| K | 目标模型这一轮最多检查的草稿 Token 数 | 限制每轮验证的候选数量 |

这只是帮助理解的通用记号，不是所有引擎共同使用的参数名。某些实现会动态决定候选长度，也可能只暴露其中一部分设置。

## 不同实现怎样保存历史

实现之间的差别主要有两点：如何找到匹配片段，以及命中后怎样保存和扩展候选。以 llama.cpp 和 vLLM 的官方文档为例：

| 实现 | 候选查找方式 | 需要留意的地方 |
| --- | --- | --- |
| vLLM `ngram` | 在当前请求的 Token 序列中做 prompt lookup | 用 `num_speculative_tokens` 设置草稿预算，并可配置查找范围 |
| llama.cpp `ngram-simple` | 在历史里找匹配的 N-gram，再复制后续 M 个 Token | 过程直观，依赖历史中已有重复 |
| llama.cpp `ngram-map-k` / `ngram-map-k4v` | 用 N-gram Key 索引候选续写；`k4v` 最多跟踪四种续写 | `k4v` 在文档中标为实验性 |
| llama.cpp `ngram-mod` | 对 N-gram 算哈希，保存哈希对应的下一个 Token | 哈希池由所有 server slot 共享，逐 Token 扩展草稿 |
| llama.cpp `ngram-cache` | 根据短 N-gram 的统计信息生成候选 | 与直接复制历史后续的实现不同；可加载外部统计数据 |

`ngram-mod` 不是把整段文本存成一条条可读记录。它为 N-gram 计算哈希并记录后继 Token；查找时从当前末尾的 N 个 Token 计算滚动哈希，取出下一个 Token 后再继续查找。llama.cpp 文档将其描述为轻量实现（约 16 MB），并说明哈希池在 server slot 之间共享。

![ngram-mod 工作方式：多个 server slot 共用哈希池；每次用末尾 Token 片段查找一个后继 Token，再把新 Token 接入下一次查找](imgs/posts/2026-12-07-ngram-speculative-decoding/ngram-mod-hash-pool.svg)

共享意味着一个请求可以利用其他请求留下的重复 Token 模式。它不是语义记忆：池子记录的是哈希和后继 Token，而不是“理解了”另一条请求的内容。若服务要求请求之间完全隔离，需要把这种共享行为纳入引擎选择与部署设计。

## 什么情况下它可能有用

N-gram 是否能提出有用候选，关键看当前可见的 Token 历史里有没有重复片段。代码改写、重复的工具调用格式、引用原文或反复出现的文档结构，可能提供这样的片段；开放式回答和创意文本则未必有。

没有匹配时，草稿器提不出可用候选，解码就接近普通路径；匹配上了也不代表目标模型会接受。检索本身、批量验证和调度都有成本，所以“没有额外草稿模型”不等于“零开销”或“一定更快”。

> N-gram 适合先做小规模对照，而不是凭任务名称推断收益。相同任务里的重复程度、目标模型和并发负载都会影响结果。

## vLLM 与 llama.cpp 的配置示例

下面的参数来自两套引擎的官方文档。名称和含义并不完全对应，实际可用选项还会随版本变化；先核对正在使用的版本。

vLLM 的 `ngram` 配置示例：

```bash
vllm serve Qwen/Qwen3-8B \
  --speculative-config '{
    "method": "ngram",
    "num_speculative_tokens": 5,
    "prompt_lookup_min": 1,
    "prompt_lookup_max": 4
  }'
```

这里 `num_speculative_tokens` 是每轮草稿预算；`prompt_lookup_min` 和 `prompt_lookup_max` 控制 prompt lookup 使用的匹配范围。具体支持的键和默认值以当前 vLLM 文档为准。

llama.cpp 的 `ngram-mod` 示例：

```bash
llama-server -m model.gguf \
  --spec-type ngram-mod \
  --spec-ngram-mod-n-match 24 \
  --spec-ngram-mod-n-min 48 \
  --spec-ngram-mod-n-max 64
```

`n-match` 是查找用的 N-gram 长度；`n-min` 和 `n-max` 是 llama.cpp 文档所列的推测 Token 数量下限和上限。它们和 vLLM 的 prompt lookup 参数不是同一组旋钮，不能直接互换。

llama.cpp 会为各推测实现打印候选生成、接受数量和耗时统计；`ngram-mod` 的耗时统计分别覆盖新 prompt 开始处理、生成候选和处理接受结果等阶段。若候选生成和处理耗时已经抵消了目标模型节省的时间，接受率再高也未必带来端到端提速。

## 怎样判断这项改动是否值得

用同一个目标模型、同一批提示词、相同采样参数和硬件，对比普通解码与启用 N-gram 后的结果。至少观察 Token 间延迟、生成吞吐、平均接受长度和草稿接受率；按代码、工具调用、普通文本等任务类型分别统计，避免某一类高重复任务掩盖其他负载的结果。

如果候选大多被拒绝，先检查上下文是否存在可复用片段，以及查找长度、候选长度是否适合当前任务。若平均接受长度上升而端到端延迟没有下降，应检查检索和验证开销，并确认瓶颈确实在逐 Token 解码。完整的对照方法见[推测解码性能调优篇](/posts/2026/12/speculative-decoding-performance-tuning/)。

N-gram 用历史检索代替[独立草稿模型](/posts/2026/12/draft-model-speculative-decoding/)来提出候选；哪种方法在具体任务里能提供更多可接受的候选，需要实测。[Suffix Decoding](/posts/2026/12/suffix-decoding/) 还可以利用已完成请求的回答；目标模型若支持原生预测模块，也可以对照 [MTP](/posts/2026/12/mtp-speculative-decoding/) 方案。

参考：[vLLM N-Gram Speculation](https://docs.vllm.ai/en/stable/features/speculative_decoding/n_gram/)、[vLLM Speculative Decoding](https://docs.vllm.ai/en/stable/features/speculative_decoding/)、[llama.cpp Speculative Decoding](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md)、[Prompt Lookup Decoding](https://github.com/apoorvumang/prompt-lookup-decoding)。

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
