# Hero 插图风格与隐喻词典

本文件是博客 hero 图（以及正文配图）的统一美术规范：固定画风、角色设定、识别标记，以及「技术概念 → 日常器物」的隐喻词典。写生图提示词前先读这一篇，再按 aigc-toolkit 的流程生成图片。

## 一、固定提示词模板

每次只改「可变主体」，固定头、固定尾原样保留。尺寸在生成命令里用 `--preset cover`（1280×545），不要把 16:9 写进提示词。

```text
[固定头]
Hand-drawn editorial illustration with fine sepia ink and graphite-pencil linework, soft colored-pencil hatching, and transparent watercolor washes on textured warm cream cotton paper (#F4EDE1); visible pencil strokes, slightly uneven ink lines, loose watercolor blooms, rough wash edges, matte handmade paper grain, inspired by hand-sketched editorial watercolor illustrations.

[可变主体]
A {具体日常场景/器物}, shown from a gentle elevated three-quarter view. {把概念翻译成 2~3 个有主次关系的实体道具，明确指派 ochre / sage green / terracotta 的位置}.

[固定尾]
Soft warm late-afternoon sunlight from upper left, gentle grounded shadows. Generous clean warm cream paper margins around the entire vignette. Limited palette of warm cream (#F4EDE1), terracotta (#C96446), ochre (#D99B38), sage green (#5F7363), and walnut brown (#3A322C). Strictly no text, no letters, no numbers, no glowing effects, no light beams, no neon, no cold blue tones, no conveyor belt, no abstract symbols, no futuristic tech elements, no smooth vector look, no airbrushed digital gradients, no 3D render.
```

使用要点：

- hero 图统一 1280×545；正文图宽度不小于 1280，可用 `--size 1280x720` 等。
- 画风基准是“铅笔手绘线稿 + 细墨线 + 透明水彩 + 彩铅排线”；保留纸张纹理、铅笔笔触和略不规则的水彩边缘，不要做成光滑矢量、数码厚涂或 3D 渲染。当前视觉基准可看 `static/imgs/posts/2026-12-24-agent-security-prompt-to-runtime/hero.webp`。
- 图片内不放可读文字、字母或数字；标题留给文章。
- 书页、便签、羊皮纸不能留白；用**无字的浅铅笔工具草图、示意线条或具体器物小图**表现内容。它们是具体物件，不是抽象符号。
- 生成后必须打开原图检查角色、道具、颜色分配和画面边界，再交给 `gen_image.py` 后处理并更新正文 alt 文案。

## 二、角色系统

| 层级 | 固定实体 | 视觉语言 | 气质与动作 |
| --- | --- | --- | --- |
| **LLM（大模型）** | 复古打字机 / 活字排字盘 / 精装大百科 | 无手脚的智慧器具，安静地输出纸条、书页或文字块 | 安静、博学、被动；适合表现“预测下一个字”或“参数里的知识” |
| **Agent（智能体）** | **浅榉木细长木头人 + 姜黄围裙 #D99B38** | 轻盈、修长、关节外露；无脸的浅色木头，脸上只有**极淡的铅笔十字中轴线**（一条水平眼位线、一条垂直中线） | 主动伸手、挑工具、探索、试探边界；站姿轻，动作方向明确 |
| **Runtime（运行时）** | **暖胡桃木矮壮工长偶（只比 Agent 的浅榉木略深）+ 鼠尾草绿马甲 #5F7363 + 圆框黄铜眼镜 + 摊开的笔记本/审计账本和笔** | 敦实、方正、暖木色；无脸，脸上架一副**圆框黄铜眼镜**；不拿钥匙，不挂铃铛 | 沉稳、审视、守规矩；随时记录、核对清单、审查动作。默认左手托摊开的笔记本、右手执笔；拦截时允许一手按门栓/挡杆，另一手扶账本或笔记本持笔 |
| **Human（人类）** | 真实的人手 / 穿暖色便服的店主 | 唯一有真实肌肤与布料质感的角色；暖灰或陶土红衣袖 | 站在更高、更外层做最终确认、接管或授权 |

**角色不是通用装饰。** 只有当文章真的在讨论 Agent、Runtime、Prompt 层、人类介入、工具调用、审批/边界等概念时，才让木头人和工长偶出镜。纯机制、模型文件、推理引擎、图像算法类文章用器物、机器和静物，不要硬塞 Agent / Runtime。

### 两个关键识别标记

1. **Agent 的极淡十字中轴线**  
   生成提示词时不要只写 “very faint”，模型往往会直接省略；要写清“thin, pale but clearly visible graphite cross”，并说明一条水平眼位线、一条垂直中线，且没有任何其他五官。
   美术素描木头人本来就有水平眼位线和垂直中线。它不是五官，不带来情绪，却能让读者一眼看出木头人正“歪着头”看向哪件工具、哪扇门。这个记号同时暗合大模型里的 Attention（注意力朝向）。

2. **Runtime 的圆框黄铜眼镜**  
   不要给 Runtime 画眼睛，直接把一副小圆框黄铜眼镜架在无脸的木头轮廓上。它传递“审视、看清规矩、严谨把关”的气质，也避免五官画崩。眼镜、马甲、摊开的笔记本和笔要作为 Runtime 的固定识别物，不能省略成背景家具。

角色不能互相串味：

- Agent 是浅色、修长、灵活、主动的；Runtime 是深色、矮壮、方正、克制的。
- Agent 的围裙是姜黄 `#D99B38`；Runtime 的马甲是鼠尾草绿 `#5F7363`，不要都穿围裙。
- Runtime 不要画成一张桌子、柜台或门；柜台、半门、木匠工坊只是它所在的**场景**，工长偶才是固定角色。
- Runtime 的木头颜色只比 Agent 的浅榉木深一点，保持暖蜂蜜棕；不要画成深黑胡桃或深肤色。
- Runtime 的固定道具是**摊开的笔记本或审计账本 + 笔**；默认左手托本、右手执笔，拦截时允许一手按门栓/挡杆、另一手扶本持笔。不要让它拿钥匙或挂铃铛。
- Human 只在需要表现人工审批、接管时出现，并且是画面里唯一有真实皮肤与布料质感的角色。

## 三、统一色板

| 用途 | 色名 | 色值 |
| --- | --- | --- |
| 纸面底色 | 暖奶油 | `#F4EDE1` |
| 核心强调 / 警示 / 危险边界 | 陶土红 | `#C96446` |
| 知识 / 高光 / 黄铜与纸张 | 赭石 / 姜黄 | `#D99B38` |
| 结构 / 边界 / Runtime | 鼠尾草绿 | `#5F7363` |
| 轮廓 / 锚点 / 深木 | 暖胡桃木棕 | `#3A322C` |

配色使用规则：

- 画面必须有暖奶油纸面留白，主体集中在左侧或中央，四周留出干净的纸边。
- 陶土红只做少量强调（挂锁、门栓、印章、关键道具），不要铺成大色块。
- 鼠尾草绿用于结构、边界、Runtime 马甲或柜体；赭石用于知识纸张、黄铜工具和 Agent 的围裙。
- 不要使用冷蓝、霓虹、发光、光束、科幻屏幕或仪表盘。

## 四、「技术概念 → 日常器物」隐喻词典

| 类别 | 技术概念 | 日常实体隐喻（首选 / 备选） | 推荐配色 | 语义说明与使用提示 |
| --- | --- | --- | --- | --- |
| **核心角色** | 大模型（LLM） | **复古机械打字机 / 活字印刷排字盘**；精装大百科堆 / 装满古书的木书柜；书房高背椅里只写纸条的老编辑 | 胡桃机身 `#3A322C` + 姜黄纸卷/书脊 `#D99B38` | 强调“预测下一个字”用打字机/排字盘；强调“博学但静态”用百科/书柜 |
| **核心角色** | Agent（智能体） | **浅榉木细长木头人，系姜黄围裙**；备选：背帆布工具包的邮差/学徒（侧影/背影） | 浅榉木 + 姜黄围裙 `#D99B38` | 固定主角 IP；无脸、关节外露；脸上保留极淡十字中轴线；行动主动、容易冲动 |
| **核心角色** | Multi-Agent（多智能体） | **围坐长木桌、互相递索引卡和工具的几个木头人** | 分别系赭石 `#D99B38` / 陶土 `#C96446` / 鼠尾草绿 `#5F7363` 围裙 | 用围裙或小帽颜色区分职责分工 |
| **核心角色** | Human-in-the-loop（人类介入） | **真实的人手或穿毛衣的店主站在柜台边**，接过账本审核盖章 | 自然肤色 + 暖灰/陶土红 `#C96446` 衣袖 | “真实人手”与“木头人”同框，语义一秒看清；只做最终确认与接管 |
| **知识与状态** | Prompt / Skill / 指令 | **羊皮纸卷、摊开的布面笔记、索引卡、便签、书签** | 奶油纸页 `#F4EDE1` + 赭石黄 `#D99B38` | Skill 优先用羊皮纸；纸面不能空白，用无字铅笔草图表现内容；门外的脆便签可用来表现“纯 Prompt 约束脆弱” |
| **知识与状态** | Context Window（上下文窗口） | **大小有限的木书桌**，桌面快摆满便签与书本，旧纸片滑到桌沿快掉落 | 原木桌 `#3A322C` + 奶油/赭石纸片 `#D99B38` | 直观表达容量上限与“挤出旧信息” |
| **知识与状态** | 模型文件 / 权重 | **厚薄不同的精装书册、档案盒**；权重书最厚，config 最薄，tokenizer 居中 | 胡桃/奶油 `#3A322C` / `#F4EDE1` + 鼠尾草绿书脊 `#5F7363` | 三个文件用三本厚薄不同的书表示；不写书名、不写数字；书册是模型知识，不是说明文档 |
| **知识与状态** | Memory / 缓存 | **药柜抽屉、带标签的档案盒、书架隔格** | 暖木/胡桃 `#3A322C` + 奶油标签 `#F4EDE1` | 抽屉开合程度可表现读取/写入状态 |
| **能力与执行** | Tool / Plugin / 函数 | **木柄黄铜工具（卡尺、扳手、剪刀、放大镜、印章、钥匙）**；Plugin 可用**带短布线的黄铜插头**或**嵌入木槽的模块化木柄工具件** | 黄铜/赭石 `#D99B38` + 木柄 `#3A322C` | 强调“可插拔”时画成嵌入木槽的工具块；Plugin 用黄铜插头或模块化工具件，同一组图保持统一，并让读者看出“从槽里取出/装入”的动作 |
| **能力与执行** | Reasoning / 长思考模型 | **装满草稿团的废纸篓 + 喝了一半的陶瓷咖啡杯 + 反复划改的稿纸与怀表** | 奶油稿纸 `#F4EDE1` + 黄铜怀表 `#D99B38` | 体现反复推演、自我修正与时间成本 |
| **运行与安全** | Runtime / Harness / 沙箱 | **暖胡桃木矮壮工长偶（只比 Agent 的浅榉木略深，固定角色）+ 实木核验柜台/半门/木匠工坊场景** | 暖胡桃木 + 鼠尾草绿马甲 `#5F7363` + 黄铜眼镜 `#D99B38` | 工长偶必须出镜，不要把它降级成书桌或背景；摊开的笔记本/审计账本 + 笔，随时记录和审查；拦截时一手按门栓/挡杆，另一手仍扶本持笔；不要拿钥匙或铃铛 |
| **运行与安全** | 安全边界 / Hook / 审批 | **门栓、黄铜小门铃、火漆印章、值班账本** | 陶土红 `#C96446` + 少量黄铜 `#D99B38` | 印章=审批放行/拒绝；账本=审计；门铃/门栓=边界拦截；由工长偶核对并记录，铃铛和印章放在门边或柜台上，不挂在工长偶身上 |
| **运行与评测** | Evaluation / Benchmark | **黄铜天平、量杯、木质直尺、游标卡尺** | 黄铜/赭石 `#D99B38` + 胡桃底座 `#3A322C` | 避免用柱状图、仪表盘等冷感 UI 图形 |
| **运行与评测** | 延迟 / 排队 / 并发 | **邮政分拣格、候客木长椅、排成一列的茶壶与茶杯** | 暖木 `#3A322C` + 鼠尾草绿 `#5F7363` + 陶土红 `#C96446` 点缀 | 绝不用发光进度条或传送带 |
| **运行与评测** | 幻觉 / 不确定性 | **歪斜的折纸、雾中模糊的盆栽、拼错一半的木质拼图** | 奶油纸 `#F4EDE1` + 褪色鼠尾草绿/陶土红 | 柔和、略带幽默感地表现“看起来像但不太对” |
| **能力与执行** | 推理引擎 / SVG 输出 | **手摇木制印刷机/压印机 + 黄铜齿轮曲柄**；图片纸页进入，卷着矢量线稿的羊皮纸出来 | 暖木 `#3A322C` + 黄铜 `#D99B38` + 奶油纸 `#F4EDE1` | 表现“三本模型文件 + 一张图片 → 一台机器 → 一条 SVG”；机器用木制印刷机，不用金属腔体或科幻设备 |

遇到新的高频概念（RAG、微调/训练、Router/网关、观测/Trace 等），按同样规律在表中补一行：先找一个可触摸的日常物件，再明确谁拿着它、放在哪个场景、用哪种颜色。

## 五、常见错误

- Runtime 只画成一张桌子、柜台或门，读者看不出它是一个有职责的角色。
- Agent 没有出镜，或者 Agent 和 Runtime 都穿同色围裙，分不清谁是谁。
- Skill 的羊皮纸/书页是空白白纸；应画无字铅笔工具草图或具体线条。
- 把 Plugin 画成普通工具而不是插头，失去“可插拔”的识别度。
- 给木头人画完整五官、眼睛或表情；只用 Agent 的十字线、Runtime 的圆框黄铜眼镜来传达视线与审视。
- Agent 的十字线只写 “very faint”，结果被模型省略，画面里看不出它在看哪里。
- 画面出现可读文字、数字、屏幕、霓虹、发光、传送带或冷蓝色。
- 文章没有 Agent / Runtime 概念，却硬把木头人塞进画面；角色系统只在文章确实讨论这些概念时使用。
- 画面过于光滑、像矢量插画或 3D 渲染；应保留铅笔/墨线笔触、纸张纹理和水彩渗化边缘。
- 让角色挤在画面边缘、被道具遮挡，或把留白全部填满。
- Runtime 木色画成深黑胡桃或深肤色；应只比 Agent 的浅榉木深一点。
- Runtime 拿钥匙、挂铃铛，或丢掉笔记本/账本与笔；拦截动作中可以让一只手按住门栓或挡杆，但另一只手仍要扶本持笔。

## 六、示例主体

以下主体可直接作为可变段参考，固定头尾按第一节补齐：

- **Agent 投递，Runtime 审核，暗世界等待**：`Cutaway illustration through a thick wall: a warm sunlit workshop fills the left 40%, a narrow sage-green wall cavity the center 20%, and a dark shadowed room the right 40%, seen from a gentle elevated three-quarter view. On the left, a tall slender pale-beech artist's mannequin with ball joints, a featureless head with a thin visible graphite cross, and an ochre apron holds an open parchment scroll with faint unlettered sketches in its left hand, reading; its right hand pushes a cream envelope into the slot of a wooden mailbox in the wall. The mailbox continues through the wall as a transparent cutaway wooden chute in the narrow sage-green cavity. Inside sits a shorter stocky warm honey-tan wooden foreman mannequin, slightly darker than the agent, wearing a clearly visible sage-green waistcoat and round brass spectacles; its head is a smooth blank wooden oval with no eyes, nose, mouth, or ears. One hand presses the envelope on the chute; the other holds a pen poised over an open cream notebook with faint marks on a narrow shelf above the chute; its blank face bends toward the letter. A terracotta-red sliding door at the right end of the chute is closed. In the dark room, a masked figure sits in deep warm shadow, cupped hands waiting below the output slot, but no letter comes out. No keys, no bells.`
- **Skill 与 Plugin**：`Inside a small carpenter's workshop, a long walnut workbench runs diagonally from a raised left side to the right edge, shown from a gentle elevated three-quarter view. On the left, a tall slender pale-beech mannequin with ball joints, a featureless wooden head with a thin but visible graphite cross, and an ochre apron leans toward a wooden reading stand holding a thick open cloth-bound manual with an ochre ribbon and faint unlettered sketches; it points at the pages while blank cream index cards with simple pencil sketches are pinned nearby. Its other hand reaches to a sage-green lined tray in the middle of the bench, lifting one modular wooden-handled brass tool piece from a slot while two differently shaped brass tool heads remain in adjacent slots. At the far right end of the bench, a terracotta-red wooden flip latch crosses the boundary. Beyond the latch, a shorter stocky warm honey-tan wooden foreman mannequin stands leaning forward, only a shade darker than the agent, not dark brown. It wears a clearly visible sage-green waistcoat and round brass spectacles; its head is a smooth blank wooden oval with no eyes, nose, mouth, or ears. One hand presses the terracotta latch, the other holds a pen poised over a small open notebook, its blank face turned toward the tool piece. No keys, no bells.`
- **Agent 递出工具，Runtime 思考**：`Inside a small carpenter's workshop, a tall slender pale-beech wooden artist's mannequin with visible ball joints, a featureless wooden head marked only by a thin, pale but clearly visible graphite cross — one horizontal pencil line at eye level and one vertical pencil line down the center of the face, no other facial features — and an ochre canvas apron stands at a small walnut workbench, shown from a gentle elevated three-quarter view. The workbench is covered with many brass wrenches of different sizes, neatly laid out in a row. The mannequin lifts one medium wrench and offers it toward a shorter stocky wooden foreman figure standing on the right; the foreman is made of warm honey-tan wood only a shade darker than the agent's pale beech, not dark brown, and has smooth carved limbs, a featureless wooden head, round brass spectacles, and a sage-green waistcoat. The foreman is a wooden mannequin, not a human: its head is a perfectly smooth, blank wooden oval with no eyes, no eyebrows, no nose, no mouth, and no ears; only a pair of round brass spectacles rests on the blank wooden face. It holds an open cream notebook with faint unlettered pencil notes in its left hand and a pencil in its right hand, its head tilted toward the offered wrench in a thoughtful, considering pause.`

- **三个模型文件 → SVG 推理引擎**：`Still life in a small carpenter's workshop: a compact wooden printing-press-like inference engine with brass gears, a brass crank, and two brass rollers sits on a long walnut table, shown from a gentle elevated three-quarter view. Three cream model books of clearly different thicknesses stand side by side in its wooden hopper: a slim book, a medium book, and one very thick book with a sage-green cover. A cream sheet bearing a simple unlettered pencil leaf is being pulled into a brass slot on the left of the press by the two brass rollers. A long parchment scroll curls out from the right side, showing the same leaf as clean hand-drawn vector curves, no text. No people, no characters, no keys, no bells.`

这套构图的含义：左侧暖世界是 Agent 和 Prompt 输入；中间 20% 鼠尾草绿夹层是 Runtime 的核验与审计；右侧暗世界与面具人代表真实世界或外部副作用；陶红小滑门关闭 = 暂时不放行。中间夹层要窄、Runtime 要压住信封或小门，右侧不能接到信。
