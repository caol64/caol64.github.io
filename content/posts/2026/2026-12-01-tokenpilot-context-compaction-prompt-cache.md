---
author: "路边的阿不"
title: Token 成本优化：上下文压缩可能让账单变贵
slug: tokenpilot-context-compaction-prompt-cache
description: ""
date: 2026-12-01 15:58:41
draft: false
ShowToc: true
TocOpen: true
tags:
  - Context Engineering
  - Prompt Caching
  - Agents
categories:
  - AI入局
---

![上下文压缩与前缀缓存示意](imgs/posts/2026-12-01-tokenpilot-context-compaction-prompt-cache/hero.webp)

Coding Agent 连续处理多个任务时，会不断把系统指令、工具定义、历史对话和工具结果带进下一次请求。上下文变长后，常见做法是删除旧内容或把它们改写成摘要。但如果改写了缓存依赖的前缀，后续请求就可能需要重新计算一大段内容：上下文变短了，成本却不一定下降。

TokenPilot 这篇论文关注的不是“尽量少留 Token”，而是同时处理两件事：**新内容进入上下文前先去掉噪声；旧内容只有确认不再有用时才淘汰。** 这样做是为了减少不必要的缓存失配，同时控制长会话的上下文规模。

## 为什么压缩后可能要重新计算

提示词缓存会保存模型处理输入时产生的 KV 状态。之后的请求如果有相同的前缀，服务就可以复用对应状态，省去重复预填充。以 OpenAI 的文档为例，缓存复用要求缓存断点之前的渲染后前缀匹配；不同服务的断点、缓存期限和计费规则并不完全相同。

缓存不是在整段历史里搜索重复句子。它关心的是：从请求开头到某个可复用位置，Token 顺序是否仍然相同。改动发生后，改动点之后的部分通常不能继续按原来的前缀复用。

下面用一组**仅用于说明的数字**看这个影响。第 n 轮请求总长 44k，前 43.6k 已命中缓存，只新增 0.4k；压缩后请求缩到 22k，但如果只有前 12k 仍与缓存相同，后面的 10k 就需要重新预填。上下文长度减半了，新产生的未缓存部分却从 0.4k 增到 10k。

![压缩缩短上下文但改写了历史：请求从 44k 缩到 22k，缓存命中前缀从 43.6k 变为 12k，新增预填从 0.4k 增至 10k；数字仅作示意](imgs/posts/2026-12-01-tokenpilot-context-compaction-prompt-cache/prefix-break-breaks-cache.svg)

> 评估压缩不能只看删掉了多少 Token，还要看它改动了多少已缓存的前缀，以及每次请求因此多算了多少未缓存输入。

## TokenPilot 把管理分成两个阶段

![TokenPilot 的两层上下文管理：入口处压缩新输入，批次边界再评估旧内容是否淘汰](imgs/posts/2026-12-01-tokenpilot-context-compaction-prompt-cache/dual-level-context-management.svg)

### 新内容进入时：先整理，再交给模型

论文把这一阶段称为 **Ingestion-Aware Compaction**。它先稳定请求布局：把时间戳、工作目录等易变字段替换为稳定占位符，并让系统指令和工具定义保持一致的顺序，减少不同轮次从开头就发生变化的机会。

工具返回的大块内容则在进入对话前做确定性整理。例如，去掉 HTML 的结构噪声、截断过长的执行结果、对重复内容去重。完整原文按内容标识存到外部 Artifact Registry；上下文里只放较短的预览和取回线索，需要细节时由 Agent 调用恢复工具读取原文。

这样做的边界也很明确：规则能稳定地缩短输入，却不能可靠判断哪些细节以后会有用。因此“预览 + 原文可恢复”是配套设计，不应只截断、不留取回方式。

### 旧内容：完成任务后不急着删除

第二阶段 **Lifecycle-Aware Eviction** 管理已经进入上下文的任务片段。TokenPilot 不把“子任务完成”直接等同于“可以删除”，而是分三种状态：

| 状态 | 含义 | 处理方式 |
| --- | --- | --- |
| `active` | 当前任务仍在使用 | 保留 |
| `completed` | 子任务结束，但后续可能还会引用 | 暂时保留 |
| `evictable` | 后续任务已不再依赖这段内容 | 到淘汰批次时移出 |

例如，多个子任务都要查阅同一个 `transcript.md`。第一个任务完成后，文件结构仍可能帮助后续任务定位内容；若马上清空历史，Agent 可能不得不重新读取和扫描文件。先标为 `completed`，等后续任务也不再依赖时再淘汰，可以避免这种重复工作。

状态不是每轮都重新判断。论文在多个批次大小中比较后，实验使用每 3 轮评估一次（`B=3`）。这是该论文测试环境下的选择，不是所有 Agent 都应照搬的固定值。批量淘汰减少了频繁改写上下文的次数，但不能保证淘汰某段历史后、它后面的 Token 仍全部命中缓存；缓存能否复用，仍取决于最终请求的前缀是否一致。

## 论文结果说明了什么

论文在 PinchBench 和 Claw-Eval 上测试了单任务重开上下文的 isolated 模式，以及历史跨任务保留的 continuous 模式。报告的成本变化如下：

| 基准 | 模式 | 基线成本 → TokenPilot | 降幅 |
| --- | --- | --- | --- |
| PinchBench | Isolated | $8.31 → $3.22 | 61% |
| Claw-Eval | Isolated | $5.16 → $2.27 | 56% |
| PinchBench | Continuous | $7.24 → $2.79 | 61% |
| Claw-Eval | Continuous | $81.52 → $10.58 | 87% |

这些是论文使用 GPT-5.4-mini、特定基准和当时计价条件得到的结果，不能直接当作其他模型或服务的节省比例。

PinchBench 连续模式的消融实验能看出两阶段各自做了什么：

| 配置 | 总成本 | 缓存未命中 Token | 总体得分 |
| --- | --- | --- | --- |
| 不做管理 | $7.24 | 5.943M | 79.2 |
| 加入口压缩 | $4.22 | 1.589M | 79.9 |
| 再加生命周期淘汰 | $2.79 | 1.549M | 81.3 |

入口压缩主要减少了重复预填；生命周期淘汰则进一步限制长期累积的上下文。第二阶段成本继续下降时，未命中 Token 数只从 1.589M 变为 1.549M，因此不能只用缓存命中率解释总成本，输入总量、输出量和缓存计价也要一起看。

另一组 PinchBench 消融测试关闭了恢复工具：得分从 80.9 降到 77.1，成本从 $2.87 升到 $4.03。论文将其归因于 Agent 无法取回完整内容后出现的重复读取和重试。这支持一个实际结论：压缩外部结果时，要同时提供可靠的原文取回通道。

## 在自己的 Agent 里怎样试

![实用上下文分区：固定前缀、随任务追加的对话、可按需取回的外部内容](imgs/posts/2026-12-01-tokenpilot-context-compaction-prompt-cache/three-zone-context-layout.svg)

可以把上下文按用途分成三块：

1. **稳定前缀**：系统指令、固定工具定义和不随请求变化的规则。变化的会话 ID、时间戳等值放到后面，或在适合的情况下用稳定占位符。
2. **当前对话**：当前任务状态和近期必须保留的结果。尽量追加新内容，避免每轮都重写前面的历史；到批次边界再评估哪些任务段还会被用到。
3. **外部内容**：完整日志、长文件和大型工具输出存到外部，用 ID 或路径引用；上下文保留足够定位的信息，并确保 Agent 能按需取回原文。

验证时要同时记录未缓存输入、缓存读取、缓存写入、输出 Token 和端到端成本。字段名称与计费口径按服务商而异；在相同请求序列上对比压缩前后，才能看出缓存损失是否抵消了 Token 减少。

TokenPilot 的关键不是永远不压缩，而是把压缩放在合适的位置：新噪声先整理，已完成但可能复用的内容先保留，确认不再相关后再批量移出。这样比只追求短上下文更接近真实目标——减少总成本，同时让缓存仍有机会复用。

研究：[TokenPilot: Cache-Efficient Context Management for LLM Agents](https://arxiv.org/abs/2606.17016)（已集成到 [LightRSI](https://github.com/zjunlp/LightRSI)）。缓存机制参考：[OpenAI Prompt Caching](https://developers.openai.com/zh-Hans/api/docs/guides/prompt-caching)、[Anthropic Prompt Caching](https://platform.claude.com/docs/zh-CN/build-with-claude/prompt-caching)。

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
