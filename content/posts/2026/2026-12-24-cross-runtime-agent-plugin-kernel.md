---
author: "路边的阿不"
title: 内核 + 薄封装：跨运行时 Agent 插件设计
slug: cross-runtime-agent-plugin-kernel
description: 一个复杂 Agent 功能往往同时包含 Skill、MCP 和 Hook，但每个宿主的插件格式、Hook 执行方式和权限模型都不一样。可移植内核加薄封装是对的，但薄有前提：执行语义的差异必须在核心里显式建模。
date: 2026-12-24 10:12:25
draft: true
ShowToc: true
TocOpen: true
tags:
  - Agents
  - MCP
  - Agent Skills
  - DeepSeek Harness
categories:
  - AI入局
---

![一个金属内核通过三块不同的转接板连接到三个插座](imgs/posts/2026-12-24-cross-runtime-agent-plugin-kernel/hero.webp)

先把这个话题里常说的“运行时”说明白：在 DSH 这样的系统里，它指承接模型输出、真正执行工具调用并管理权限与会话状态的那层程序。跨出 DSH 后，Codex、Claude Code、Antigravity 也各有自己的运行时，它们都是这样的宿主程序。

把范围放大到一个更常见的工程问题：如果同一个小功能要同时支持多个 Agent 宿主，Skill、MCP 和 Hook 该由谁来打包，内核与适配层之间又该怎么分工？

假设你要做一个代码审查工作流：它需要一套 Skill 告诉 Agent 怎么审、一个 MCP server 提供代码库和测试结果、一个 Hook 在写文件前检查修改范围。现在要让它在 DSH、Codex、Claude Code、Antigravity 里都能用。

直观的做法是复制四份：每份放同样的 Skill，接同样的 MCP，写一份各宿主能认的 Hook 配置。很快就会出现第二个问题：改了 Skill 里的一句话，四份要同步；换了一个 MCP server 的启动参数，四份都要改；某个 Hook 在 A 宿主能硬拦，在 B 宿主却只能做事后检查。

所以“做一个可移植内核，再给每个宿主写一层薄封装”是一个很自然的方案。方向是对的，但“薄”是有条件的。适配层可以抹平目录结构、配置文件格式和安装方式；但同一个 Hook 在不同宿主里什么时候执行、能不能拒绝、要不要审批，这些是宿主运行时本身的规则，适配层改不了。

## 三种组件，三种可移植程度

一个完整的 Agent 功能通常由三类东西组成，它们的可移植程度并不一样：

| 组件 | 作用 | 可移植程度 | 主要差异 |
| --- | --- | --- | --- |
| Skill | 给模型的操作说明和流程 | 高 | 目录位置、发现方式 |
| MCP | 连接外部工具和数据源 | 较高 | transport、配置格式、协议版本 |
| Hook | 在运行时事件上检查、拦截或补充信息 | 低 | 进程内插件、外部脚本、权限与信任模型 |

Skill 本质上是一份文本，换一个宿主，主要改的是目录结构；MCP 有公开协议，但不同客户端的配置方式和传输层支持程度不同；Hook 更难处理，因为它直接碰到“谁来决定动作能不能执行”这个问题，而这恰恰是各宿主的运行时核心。

DSH 的 Hook 是进程内插件，可以直接监听 `tools/pre-execute`，在工具执行前返回允许、拒绝或询问，插件还能持有状态、访问执行上下文。其他宿主也可能提供生命周期钩子，但有的通过外部脚本和 JSON 配置实现，有的把权限放在独立的规则层。即便语义看起来相似，执行位置和信任模型也不一样。

这里不能简单地画一条“DSH 在进程内、别家在进程外”的线。DSH 本身也提供 `dsh-hooks-claude-code`、`dsh-hooks-codex` 之类的桥接器，用来把外部 Hook 配置映射到自己的扩展点。这说明生态在互相靠拢，但也说明“同一份 Hook 配置在四个宿主上完全等价”是一个需要证明的命题，而不是默认事实。

## 已经出现的三条统一路线

面对这种碎片化，目前能看到三种不同层次的尝试。

### Agent Plugins 1.0：统一“盒子”

它统一的是**包结构**：清单、Skill 位置、MCP 配置。安装、权限、治理和运行时行为仍由各客户端自己决定。换句话说，它让“盒子”看起来一样，但没有规定盒子里的东西怎么执行。

### CataForge：用一套规范生成各平台产物

它的核心是**适配器**：核心运行时不直接依赖某个 IDE，由适配器负责把统一的 Agent / Skill / Hook / MCP 定义映射到目标平台。降级路径是它承认差异的方式：如果目标平台没有等价的 Hook 能力，就退到规则注入或提示检查，而不是假装能力相同。

### agentpack：把依赖钉住，再按宿主渲染

它解决的是**分发和一致性问题**：同一份依赖在不同机器上得到相同的版本。它不承诺各宿主的运行时语义一致；渲染只是把包变成宿主能读的形式。

这三条路线可以同时存在：Agent Plugins 解决包格式，CataForge 解决工作流到平台的翻译，agentpack 解决版本固定和分发。它们都没有、也很难单独解决一个问题：同一种 Hook 语义在不同宿主上的强制力不一样。

## 薄封装薄不了的三处

### 1. Hook 的强制力

一个 Hook 可能只是记录日志，也可能在工具执行前硬拒绝。后者需要宿主在正确的执行点调用它，并且允许它阻止动作。如果目标平台的钩子只能在动作后运行，或者只能给模型提供建议，那么同一个“阻止写文件”的策略在那里就退化成了提示或事后检查。

这不是代码写得对不对的问题，而是宿主提供的能力不同。内核必须知道：这个 Hook 是“必须强制”还是“尽力而为”；如果宿主只能提供较弱的能力，是拒绝安装、降级运行，还是把安全等级明确标出来。

比如一个“写文件前拒绝”的 Hook，如果目标宿主只能提供动作完成后的通知，内核就不应把它当成同等能力：要么拒绝在这个宿主上启用这项保护，要么在能力契约里标记为降级，并让用户知道安全保证发生了变化。

### 2. MCP 的 transport 与版本

MCP 是协议标准，但连接方式并不只有一种：stdio、HTTP 等 transport 在不同客户端上的支持情况不同，协议版本的组合也可能出现不兼容。一个 MCP server 在 A 宿主上能启动，不代表在 B 宿主上只要复制 `mcp.json` 就能工作。

因此内核不能假设“写一份 MCP 配置就处处可用”。它需要在打包时声明自己依赖的 transport 和协议范围，在安装或启动时检测宿主能力，遇到不支持的组合给出明确错误，而不是等运行到一半才发现工具列表是空的。

### 3. 治理与权限

安装谁来批准、权限由谁授予、Hook 修改后是否需要重新信任、用户能不能禁用某个组件，这些都属于宿主的治理范围。Agent Plugins 1.0 这类标准有意不统一这些部分，把它们留给客户端；这意味着同一个插件包在不同产品里，用户看到的风险提示、默认权限和可配置程度都可能不同。

对内核来说，能做的是**声明需要什么治理语义**，例如“这个 Hook 必须在执行前生效，否则安全保证不成立”；但它不能保证每个宿主都提供等价的治理。如果功能的安全性依赖于某个 Hook 的强制力，那么跨运行时本身就意味着安全保证的等级会随宿主变化。

## 内核应该长什么样

```mermaid
%%{init: {"theme":"base","wrap":true,"themeVariables":{"fontSize":"14px","textColor":"#334155","primaryColor":"#eff6ff","primaryBorderColor":"#3b82f6","primaryTextColor":"#1e3a8a","lineColor":"#94a3b8"}}}%%
flowchart TB
    K["可移植内核<br/>Skill · MCP · Hook<br/>能力声明"]
    A1["薄适配层<br/>DSH 插件"] --> K
    A2["薄适配层<br/>Codex 插件包"] --> K
    A3["薄适配层<br/>Claude Code 插件包"] --> K
    A4["薄适配层<br/>Antigravity 插件包"] --> K
    K --> M["外部 MCP server / 工具"]
```

内核里真正需要沉淀的，不只是 Skill 文本和 MCP 启动命令，还有一份**能力契约**：

| 需要声明的 | 为什么 |
| --- | --- |
| 依赖哪些组件 | Skill、MCP、Hook 分别需要宿主提供什么 |
| Hook 需要什么强度 | 只在动作前拒绝，还是动作后记录即可 |
| 宿主不支持时怎么办 | 拒绝安装、降级运行，还是提示用户 |
| 依赖的 MCP transport / 协议范围 | 避免在不支持的宿主上静默失败 |
| 需要的治理语义 | 审批、权限、信任变更由谁负责 |

这份契约让适配层可以做两件事：在安装时检查宿主是否满足要求，在运行时不假装自己拥有宿主没有的能力。薄封装因此可以保持薄：它只负责把内核声明翻译成宿主的原生格式，不需要在每一层重写业务逻辑。

## 结语

“内核 + 薄封装”是跨运行时 Agent 插件的合理方向，但它不是“写一次，到处一样”。Skill 可以基本一致，MCP 可以按协议对接，Hook 的执行位置和权限模型却很难抹平。

一个真正可用的跨运行时内核，不是在四个宿主上看起来一样，而是在每个宿主上都诚实地知道自己的能力边界在哪里：哪些能力是强制的，哪些只是建议，哪些宿主上只能降级，哪些情况下应该拒绝安装。

延伸阅读：

- [Agent 安全的主防线，正在从 Prompt 层移到 Runtime 层](/posts/2026/12/agent-security-prompt-to-runtime/)
- [Skill 给知识，Plugin 给能力：DSH 里的 Agent 能力分层](/posts/2026/12/dsh-skill-plugin-tool-layers/)
- [模型负责提议，运行时负责裁决：Agent 是怎么选中一个工具的](/posts/2026/12/how-agent-chooses-tool-calls/)

参考链接：

- [DeepSeek Harness 文档](https://deepseek-harness.github.io/deepseek-harness/)
- [DSH 扩展插件实操手册](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/cookbook/extension-cookbook.zh.md)
- [Agent Plugins 参考（VS Code）](https://code.visualstudio.com/docs/agents/reference/agent-plugin-reference.md)
- [OpenAI Plugins 文档](https://developers.openai.com/zh-Hans/plugins/build/plugins)
- [CataForge](https://github.com/lync-cyber/CataForge)
- [agentpack](https://pkg.go.dev/github.com/olegpustovit/agentpack)
- [Claude Code Hooks](https://code.claude.com/docs/en/hooks-guide)
- [Antigravity Hooks](https://antigravity.google/docs/hooks.md)
- [Antigravity Plugins](https://antigravity.google/docs/plugins/)

---

欢迎关注我的公众号，第一时间获取最新文章。

![](https://babyno.top/imgs/qrcode.jpg)
