---
author: "路边的阿不"
title: 推测解码：AgentSpec——让推测策略看懂 Agent 工作流
slug: agentspec-speculative-decoding
description: AgentSpec 利用 Agent 工作流中的语义分段限制候选检索，再按历史续写的一致程度分配批次推测预算。本文解释它的机制、实验结果和接入边界。
date: 2026-12-17 09:10:44
draft: false
ShowToc: true
TocOpen: true
tags:
  - 推测解码
  - LLM推理
  - Agents
categories:
  - AI入局
---

![木柜的三只抽屉分别装着圆形、三角形和方形代币，右侧天平向整齐重复的那一盘倾斜](imgs/posts/2026-12-17-agentspec-speculative-decoding/hero.webp)

一个 Agent 通常会先分析任务，再调用工具、读取结果，最后组织回答。这些阶段的文本可能相似，但后续写法并不一样；同一个阶段在不同请求之间又可能反复出现。AgentSpec 利用的就是这两点：

> 草稿只从同类语义片段里找，推测预算则优先给历史上更容易续写成功的请求。

它没有改掉推测解码的主流程：草稿模型或历史记录提出候选，目标模型负责验证。

## 为什么 Agent 场景更容易拖慢推测解码

推测解码的基本流程可以回看[基础篇](/posts/2026/11/speculative-decoding-llm-inference-acceleration/)。它能不能提速，不只看候选准不准，还要看验证成本和批次调度。

Agent 的一次任务会产生多次请求，分别处于分析、工具调用、结果总结等阶段；服务端还会把多个请求放进同一个批次。论文把问题归纳成两类：

- **候选容易被拒绝**：重复内容大多出现在同一查询、同一语义片段内。普通 N-gram 或 Suffix Decoding 不区分阶段，可能拿最终回答去预测工具调用。
- **推测预算分配不合理**：有些请求历史重复很多，容易猜中；有些请求几乎没有可复用内容。平均分配会让前者不够用，也会让后者浪费验证计算。

批次变大后，验证每个候选的成本也会上升。论文在 A100 上观察到，批次超过约 256 后，验证成本已经接近普通解码，部分基线甚至更慢。所以，接受率高并不等于整体一定更快。

## 机制一：只在同类片段里找候选

应用需要随请求传入三类信息：

- `agent-id`：哪个 Agent；
- `query-id`：哪次用户查询；
- `structure`：语义片段的起止标记，例如一次工具调用或一段代码。

服务端跟踪当前生成到了哪个片段，只从**同一 Agent、同一查询、同一片段类型**的历史里找候选。正在生成工具调用参数时，就不会拿最终回答的历史来凑草稿。

标记可能落在 Token 中间，不能每一步都重新调用 tokenizer。论文用缓存的 Token 到字符串映射，再用增量状态机跟踪当前片段。这样改的是候选检索范围，验证机制不变。

```mermaid
%%{init: {"theme":"base","wrap":true,"themeVariables":{"fontSize":"14px","textColor":"#334155","primaryColor":"#eff6ff","primaryBorderColor":"#3b82f6","primaryTextColor":"#1e3a8a","lineColor":"#94a3b8"}}}%%
flowchart LR
    app["Agent 提供<br/>结构标签"] --> block["识别当前<br/>语义片段"]
    block --> history["检索同类片段<br/>历史续写"]
    history --> score["比较候选<br/>续写一致度"]
    score --> budget["分配批次<br/>草稿预算"]
    budget --> verify["目标模型<br/>并行验证"]
    verify --> result["接受候选<br/>或修正"]
    classDef core fill:#1e3a8a,stroke:#1e3a8a,color:#ffffff
    classDef draft fill:#ecfeff,stroke:#0891b2,color:#155e75
    classDef good fill:#d1fae5,stroke:#10b981,color:#047857
    class app,verify core
    class block,history,score,budget draft
    class result good
```

| 方法 | 候选来源 | 额外依赖 |
| --- | --- | --- |
| N-gram | 当前请求里的 n-gram 续写 | 无 |
| Suffix Decoding | 已完成请求的全局后缀树 | 无 |
| Draft Model | 独立小模型 | 草稿模型 |
| EAGLE / MTP | 目标模型自身或内部特征 | 相应预测头 |
| AgentSpec | 按 Agent、查询、片段隔离的历史续写 | 应用传结构信息 |

## 机制二：把预算给更容易猜中的请求

AgentSpec 会在同一查询、同一片段内比较多条历史续写，估算它们共享前缀的比例，再结合参与比较的续写数量，得到一个冗余度分数。历史越一致、样本越充分，分数越高。

系统先估算当前批次能承受多少推测预算：批次越大，验证越贵，预算通常越小。然后按冗余度分配，分数高的请求拿更长的草稿，分数低的只保留最有把握的前缀。

所以它不是固定规则，也不是把某个请求没用完的 Token 直接匀给别人，而是先算整批预算，再按请求的历史重复程度分配。论文报告，状态维护和冗余度计算的额外开销不到 2ms。

## 论文结果怎么理解

论文基于 vLLM 0.12.0、A100 80GB 和最大批次 256，测试了 4 个模型、4 类 Agent 负载及 Spec-Bench，对比 N-gram、Suffix Decoding、EAGLE-3 和 MTP。

| 指标 | 结果 |
| --- | --- |
| 相对普通解码的最高 goodput | 2.02× |
| 相对最佳推测解码基线的最高 goodput | +104% |
| 非 Agent 负载 | 1.14×，子集最高 1.40× |

最高的 2.02× 来自 GPT-OSS-20B 的代码生成 Agent，不是普遍预期。同一张表里，Qwen-3-8B 在四个 Agent 负载上的提升是 1.07× 到 1.31×。

这些数字还要结合指标来看：goodput 是整个工作负载生成的 Token 数除以总执行时间，不是单个请求的等待时间。收益也依赖模型、硬件、批次大小和工作流重复程度。

AgentSpec 的接入成本不能忽略：应用要传 Agent、查询和语义边界，服务端要实现片段检索、状态跟踪和预算分配。没有显式结构的版本也能超过基线，但通常不如完整版。

## 现在能不能直接用

> 现成的推理引擎里还不能直接打开 AgentSpec。

截至论文所对应的实现，vLLM 官方推测解码文档没有 AgentSpec 参数。vLLM 有实验性的自定义 speculative plugin 入口，但检索、状态机和预算分配仍要自己实现；llama.cpp 也没有对应机制。

如果只是想先验证批处理收益，可以先用引擎已有的 [N-gram](/posts/2026/12/ngram-speculative-decoding/)、[Suffix Decoding](/posts/2026/12/suffix-decoding/)、[Draft Model](/posts/2026/12/draft-model-speculative-decoding/)、[EAGLE](/posts/2026/12/eagle-speculative-decoding/) 或 [MTP](/posts/2026/12/mtp-speculative-decoding/)，再按[性能调优篇](/posts/2026/12/speculative-decoding-performance-tuning/)的口径测 goodput、延迟和接受率。

评估 AgentSpec 时可以按这个顺序：

1. 用真实 Agent 请求、相同并发和模型配置，对比普通解码和 N-gram。
2. 如果 N-gram 已经有效，而且阶段清晰、同类片段重复多，再考虑插件版。
3. 如果是单轮聊天、几乎没有可复用片段，或服务本身不成批，通常不值得增加接口和状态管理。

## 它的边界

AgentSpec 解决的是 Agent 服务的两个系统问题：跨阶段检索会带来无效候选，批次内请求的推测价值又不一样。它没有解决所有问题：

- **结构标记未必稳定**：缺失、嵌套、跨 Token、流式截断和重试都会增加状态机的失败情况。
- **查询隔离有成本**：服务端需要保存和索引查询片段，多租户还要处理权限、清理和存储范围。
- **收益依赖工作流**：开放式推理或一次性生成的重复续写可能很少，状态维护反而成了负担。
- **批次动态性仍待验证**：连续批处理下请求不断进出，冗余度估计是否稳定，论文没有展开。

> AgentSpec 的价值不在于换了一个更强的验证器，而在于把 Agent 的工作流结构带进候选检索和批次调度。前提是工作流有足够重复，应用也愿意暴露这些结构信息。

参考：

- [AgentSpec: Speculative Decoding for Batch Inference of LLM Agents（EMNLP 2026）](https://arxiv.org/abs/2608.24004)
- [Microsoft Research：AgentSpec](https://www.microsoft.com/en-us/research/publication/agentspec-speculative-decoding-for-batch-inference-of-llm-agents/)
- [vLLM：Speculative Decoding](https://docs.vllm.ai/en/stable/features/speculative_decoding/)
- [llama.cpp：Speculative Decoding](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md)

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
