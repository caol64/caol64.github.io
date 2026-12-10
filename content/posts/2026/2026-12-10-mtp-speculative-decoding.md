---
author: "路边的阿不"
title: 推测解码：MTP——让模型学会一次预测多个 Token
slug: mtp-speculative-decoding
description: MTP 既可能指训练时的多 Token 预测目标，也可能指推理时的原生草稿模块。本文拆开两种含义，解释架构、引擎支持和实测边界。
date: 2026-12-10 08:09:55
draft: false
ShowToc: true
TocOpen: true
tags:
  - 推测解码
  - LLM推理
  - MTP
categories:
  - AI入局
---

![MTP：模型原生多 Token 预测与验证](imgs/posts/2026-12-10-mtp-speculative-decoding/hero.webp)

语言模型通常按自回归方式生成：先预测下一个 Token，再把它放回上下文，继续预测下一个。推测解码要打破这段串行过程，就得在目标模型正式确认之前先提出候选。

MTP（Multi-Token Prediction，多 Token 预测）听起来像是直接让模型“一次写出一串”。实际情况是：它可能指**训练时同时预测多个未来位置的目标函数**，也可能指**推理时可用来起草候选的模型模块**。训练目标和推理接口有关联，却不能画等号。推测解码如何验证候选，见[系列第一篇]({{< ref "/posts/2026/2026-11-25-speculative-decoding-llm-inference-acceleration.md" >}})。

## 两种 MTP，不是一回事

普通语言模型在位置 `t` 预测 `t+1`：

`L = -Σ log P(x[t+1] | x[≤t])`

多 Token 预测把未来多个位置也纳入训练。模型在读过同一段上下文后，除了学习下一个 Token，还要学习更远位置的 Token。这样可以让训练信号更密集，但**同一位置上的多个预测，不一定彼此接续**。

Meta 的研究使用共享 Transformer 主干，并在其上放置多个独立输出头：每个头预测一个不同的未来位置。训练时这些预测可以并行计算。论文也测试了把额外输出头用于自推测解码；但“训练时有多个头”本身不等于推理时能无条件并行生成任意长度的文本。候选仍要按推测解码的规则交给目标模型验证。

```mermaid
%%{init: {"theme":"base","wrap":true,"themeVariables":{"fontSize":"14px","textColor":"#334155","primaryColor":"#eff6ff","primaryBorderColor":"#3b82f6","primaryTextColor":"#1e3a8a","lineColor":"#94a3b8"}}}%%
flowchart LR
    ctx["已有上下文"] --> trunk["共享主干"]
    trunk --> h1["预测 t+1"]
    trunk --> h2["预测 t+2"]
    trunk --> h3["预测 t+3"]
    h1 --> verify["推理时交给目标模型验证"]
    h2 --> verify
    h3 --> verify
```

DeepSeek-V3 采用另一种结构：它用多个 MTP 模块**按预测深度顺序接力**。每个模块接收主模型或前一深度的表示，以及相应 Token 的 Embedding，再预测更远的 Token；Embedding 和输出头与主模型共享。这样保留了从近到远的因果链，不是 Meta 论文里多个独立输出头的简单复制。DeepSeek-V3 报告也明确说明，训练后可以在推理时丢弃 MTP 模块，或将它们改作推测解码草稿器。

> 看见“MTP”时，先确认它说的是训练目标、模型里的预测模块，还是推理引擎已经接通的草稿路径。

## MTP 为什么能加速推理

MTP 模块如果能根据目标模型的计算结果提出后续 Token，就不必再加载一个独立的小模型。流程仍然是“先猜，再验”：主模型产生当前状态，MTP 模块延伸出候选，目标模型并行检查它们；接受的候选保留，第一次不匹配的位置由目标模型给出正确结果。

这与[Draft Model]({{< ref "/posts/2026/2026-12-08-draft-model-speculative-decoding.md" >}})的差别在于草稿来源。Draft Model 需要额外的小模型；MTP 则依赖目标模型自身带有、且推理引擎能调用的预测模块。两种方法最终都由目标模型验证，MTP 不是跳过验证的捷径。

它和[N-gram]({{< ref "/posts/2026/2026-12-07-ngram-speculative-decoding.md" >}})也不同：N-gram 从当前请求已有的 Token 里找重复片段，MTP 则调用模型内部经过训练的预测模块。

## 哪些模型和引擎能用

DeepSeek-V3 技术报告把 MTP 作为训练目标和模型架构的一部分，并指出它可以用于推测解码。Qwen3-Next 模型卡也把 MTP 列为其预训练与推理设计的一部分。但这只能说明模型包含相关机制，不能单独证明任意引擎版本都能调用它。

例如，vLLM 的 MTP 文档给出 MiMo-7B 和 Gemma 4 Assistant 的服务配置，并明确提醒 MTP 只适用于 vLLM 已支持的模型家族；其配置入口是 `method: "mtp"`。Speculators 文档则说明，它的 MTP 微调流程面向带原生 MTP 层的模型，列举了 Qwen3-Next 和 Qwen3.5。后者是特定的微调与部署路径，不能据此推断任何 vLLM 版本都能直接对这些模型启用通用 MTP。

```bash
vllm serve XiaomiMiMo/MiMo-7B-Base \
  --speculative-config '{"method":"mtp","num_speculative_tokens":1}'
```

这是 vLLM 文档中的示例组合，不是所有模型都适用的通用命令。改用其他模型前，要同时核对目标权重、MTP 模块格式、引擎版本和配置文档。

SGLang 也提供 MTP 推测解码路径；其文档以 MiMo 为例，通过 `EAGLE` 算法入口调用模型内置的多 Token 预测模块。不同引擎即使实现相近机制，参数名称和底层接线方式也可能不同。

截至本文核对的官方文档，llama.cpp 的推测解码指南列出了 Draft Model、EAGLE-3、DFlash 和 N-gram 等实现；MLX-LM 的项目说明则主要描述其支持模型与生成接口。它们都不足以证明“所有带 MTP 的模型都能直接使用”。若目标模型的 MTP 路径没有明确的官方示例，应先按普通解码部署，不能只凭模型卡里的 MTP 字样打开某个推测解码参数。

## 它的收益和代价

MTP 的优点是**减少额外草稿模型的权重、KV Cache 和模型配对工作**。但它并非零成本：MTP 模块仍要计算，验证仍要运行；如果候选经常被拒，或者 GPU 已经被高并发请求占满，额外工作可能抵消少做的解码轮数。

模块还与模型结构和权重绑定。换一个目标模型、量化版本或推理引擎，原来的 MTP 模块不一定能直接复用。预测深度也不是越大越好：候选变长，目标模型需要检查的位置增加，后续位置通常也更容易被拒。

因此，MTP 的定位不是“给任意模型外挂一个加速插件”，而是“目标模型和引擎都原生支持时，少加载一套草稿模型”。它是否更快，要用目标业务的 Prompt、并发和输出长度来验证。下一篇会介绍另一种需要专用草稿模块、但利用目标模型隐藏特征的路线——[EAGLE]({{< ref "/posts/2026/2026-12-10-eagle-speculative-decoding.md" >}})。

## 参考资料

- [Better & Faster Large Language Models via Multi-token Prediction（Meta，ICML 2024）](https://arxiv.org/abs/2404.19737)：共享主干、多输出头的多 Token 训练目标，以及自推测解码实验。
- [DeepSeek-V3 Technical Report](https://arxiv.org/abs/2412.19437)：顺序 MTP 模块、训练目标及推理时的使用方式。
- [Qwen3-Next 模型卡](https://huggingface.co/Qwen/Qwen3-Next-80B-A3B-Instruct)：模型架构和 MTP 特性说明。
- [vLLM：MTP](https://docs.vllm.ai/en/stable/features/speculative_decoding/mtp/)：vLLM 的模型专属 MTP 配置与示例。
- [vLLM Speculators：MTP](https://docs.vllm.ai/projects/speculators/en/latest/user_guide/algorithms/mtp/)：MTP 微调及适用模型说明。
- [SGLang：Speculative Decoding](https://docs.sglang.io/docs/advanced_features/speculative_decoding.md)：SGLang 的 MTP 与 EAGLE 配置示例。

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
