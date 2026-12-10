---
author: "路边的阿不"
title: 推测解码：EAGLE——利用隐藏状态预测未来 Token
slug: eagle-speculative-decoding
description: EAGLE 利用目标模型的隐藏特征生成草稿，但 EAGLE-1/2 与 EAGLE-3 的预测对象并不相同。本文解释特征不确定性、动态推测树和工程适配。
date: 2026-12-10 08:19:55
draft: false
ShowToc: true
TocOpen: true
tags:
  - 推测解码
  - LLM推理
  - EAGLE
categories:
  - AI入局
---

![EAGLE：利用目标模型隐藏特征生成候选](imgs/posts/2026-12-10-eagle-speculative-decoding/hero.webp)

[Draft Model]({{< ref "/posts/2026/2026-12-08-draft-model-speculative-decoding.md" >}})让小模型独立猜 Token，再请大模型验证。EAGLE 走得更近一步：草稿器会读取目标模型已经算出的内部特征，再据此提出候选。

这里的“特征”不是模型能读懂的一段文字，而是 Transformer 中间层里的一组数字。EAGLE-1 和 EAGLE-2 在特征空间里预测未来；EAGLE-3 则改为直接预测 Token。它们共享“借用目标模型内部信息”的思路，但不能混成同一种预测机制。

## EAGLE-1：先预测特征，再得到 Token

Transformer 的每一层都会把输入变成一组隐藏状态。EAGLE-1 使用目标模型**倒数第二层**的特征，也就是接近输出层、但还没经过最终语言模型头（LM head）的表示。论文观察到，这些特征序列比 Token 序列更容易向前延伸：草稿网络先预测下一个特征，再借用目标模型的 LM head 把它转换成候选 Token。

不过，特征预测有一个不直观的难点：**下一个特征取决于实际生成的 Token**。比如同一个前缀后面可能采样出不同 Token；它们会让后续隐藏特征走向不同分支。只看当前特征，草稿网络不知道目标模型刚才选了哪条路。

EAGLE 的处理方法是把 Token 序列提前一个时间步作为输入。草稿器既读取目标模型提供的特征，也看到已经确定的 Token，于是能按实际 Token 条件预测下一步特征。候选仍交给目标模型验证，因而推测解码的正确性来自验证过程，而不是草稿器每次都猜中。

这一步与[系列第一篇]({{< ref "/posts/2026/2026-11-25-speculative-decoding-llm-inference-acceleration.md" >}})讲的通用验证规则相同；EAGLE 改变的是草稿怎么产生，不是目标模型负责最终判断这一点。

```mermaid
%%{init: {"theme":"base","wrap":true,"themeVariables":{"fontSize":"14px","textColor":"#334155","primaryColor":"#eff6ff","primaryBorderColor":"#3b82f6","primaryTextColor":"#1e3a8a","lineColor":"#94a3b8"}}}%%
flowchart LR
    feature["倒数第二层特征"] --> eagle["EAGLE 草稿网络"]
    token["前移一位的 Token"] --> eagle
    eagle --> candidate["候选 Token"]
    candidate --> verify["目标模型验证"]
    verify --> output["接受或修正"]
```

## EAGLE-2：让推测树随上下文变化

EAGLE-1 使用固定的推测树结构。树的分支数和深度如果对所有位置都一样，容易在简单位置浪费候选预算，也可能在难预测的位置分配不足。

EAGLE-2 的核心变化是**按上下文动态调整草稿树**。它利用草稿器的置信度近似候选被接受的概率，再把计算预算放到更可能被目标模型接受的分支上。论文指出，草稿置信度与接受率之间的关系在其实验中较为接近；这不是对所有模型、任务都成立的精确等式。

所以，EAGLE-2 不只是把一条 Token 链变宽，而是让“树往哪里长”取决于当前上下文。论文报告的加速比只适用于论文使用的模型、硬件、任务和并发设置，不能直接当成部署承诺。

## EAGLE-3：改为直接预测 Token

EAGLE-3 不再沿用 EAGLE-1/2 的特征预测目标。论文发现，要求草稿器准确复现隐藏特征，可能限制它直接提高 Token 接受率的能力。于是 EAGLE-3 让草稿器**直接预测 Token**，并融合目标模型多个层级的特征，而不只依赖单一高层特征。

它还使用 *training-time test*（训练时模拟推理）：训练草稿器时，让它经历与实际逐步生成相近的输入变化，减少“训练时看见标准答案、推理时只能看自己的预测”之间的落差。

因此，准确的说法是：EAGLE-3 仍然依赖目标模型的内部特征和专用草稿模型，但它不再是 EAGLE-1 那种“自回归预测隐藏特征，再转换成 Token”的同一机制。

| 版本 | 草稿器主要预测什么 | 关键改动 |
| --- | --- | --- |
| EAGLE-1 | 倒数第二层特征 | 用前移一位的 Token 缓解特征不确定性 |
| EAGLE-2 | 特征，并扩展成候选树 | 按上下文置信度调整树的分支和深度 |
| EAGLE-3 | Token | 训练时模拟推理，并融合多层特征 |

## 它和 MTP、Draft Model 的关系

[MTP]({{< ref "/posts/2026/2026-12-10-mtp-speculative-decoding.md" >}})使用目标模型自身训练好的多 Token 预测模块；EAGLE 使用一个专用草稿网络读取目标模型特征；Draft Model 则通常是独立的小语言模型，只根据 Token 上下文生成候选。

EAGLE 因此比普通 Draft Model 更依赖目标模型的内部结构：草稿网络需要知道从哪些层读取特征，特征维度、Tokenizer、模型检查点也要匹配。它通常需要专门训练或下载配套权重，不是把任意小模型接到大模型后面就能得到 EAGLE。

## 在推理引擎中使用

vLLM 文档提供 EAGLE 和 EAGLE-3 的配置示例；草稿模型必须与目标模型匹配。以下是 EAGLE-3 的结构示意，尖括号处需要替换成经过验证的一对模型：

```bash
vllm serve <target-model> \
  --speculative-config '{
    "method": "eagle3",
    "model": "<matching-eagle3-draft>",
    "num_speculative_tokens": 3
  }'
```

SGLang 文档也分别列出 EAGLE-2 和 EAGLE-3 的配置入口，例如 `--speculative-algorithm EAGLE3` 和 `--speculative-draft-model-path`。llama.cpp 当前推测解码文档列有 `draft-eagle3`，并说明其草稿读取目标模型隐藏状态；这不能推出它支持所有 EAGLE 版本或所有检查点。

实际启动前至少核对四项：目标与草稿是否为同一配对、引擎版本是否支持该架构、Tokenizer 和隐藏层配置是否一致、推测步数与树宽是否在当前后端支持范围内。引擎文档随版本变化，应该以部署版本对应的文档和启动校验为准。

## EAGLE 什么时候值得测试

EAGLE 的潜在优势来自两处：草稿器能利用目标模型已经产生的特征，减少独立小模型重复计算；动态树或更好的特征利用也可能增加每轮接受的 Token 数。但这不代表草稿生成没有成本。特征读取与传输、专用网络计算、树结构验证和显存占用，都会进入真实耗时。

低并发、目标模型受显存带宽限制时，额外计算可能比较容易被并行验证抵消；高并发时，草稿计算可能与目标模型争用 GPU。应把 EAGLE 与普通解码、Draft Model、[MTP]({{< ref "/posts/2026/2026-12-10-mtp-speculative-decoding.md" >}})放在同一套 Prompt 和并发条件下比较，而不是只比较论文中的加速数字。指标与测试方法见[系列性能调优篇]({{< ref "/posts/2026/2026-12-10-speculative-decoding-performance-tuning.md" >}})。

> EAGLE 的价值不在于“用了隐藏状态就一定更快”，而在于目标模型特征能否让草稿器以足够低的代价，提出更多可接受的候选。

## 参考资料

- [EAGLE: Speculative Sampling Requires Rethinking Feature Uncertainty（ICML 2024）](https://proceedings.mlr.press/v235/li24bt.html)：EAGLE-1 的特征级自回归与 Token 前移机制。
- [EAGLE-2: Faster Inference of Language Models with Dynamic Draft Trees（EMNLP 2024）](https://aclanthology.org/2024.emnlp-main.422/)：上下文感知的动态推测树。
- [EAGLE-3: Scaling up Inference Acceleration of Large Language Models via Training-Time Test](https://arxiv.org/abs/2503.01840)：直接预测 Token、training-time test 和多层特征融合。
- [vLLM：EAGLE Draft Models](https://docs.vllm.ai/en/stable/features/speculative_decoding/eagle/)：EAGLE / EAGLE-3 配置示例。
- [SGLang：Speculative Decoding](https://docs.sglang.io/docs/advanced_features/speculative_decoding.md)：EAGLE-2、EAGLE-3 和 MTP 的引擎配置。
- [llama.cpp：Speculative Decoding](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md)：当前列出的草稿类型与 EAGLE-3 配置方式。

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
