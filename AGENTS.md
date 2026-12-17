# 项目协作指南

## 项目概览

这是一个使用 Hugo 构建、通过 GitHub Pages 发布的多语言技术博客：

- 站点配置：`hugo.yml`
- 中文文章：`content/posts/**/*.md`
- 英文文章：通常使用同名 `.en.md` 文件
- 文章模板：`archetypes/post.md`
- 静态资源：`static/`
- 自定义主题样式：`assets/`
- 主题：`themes/PaperMod/`
- 生成目录：`public/`（不要手工编辑，也不要提交构建产物）

## 基本原则

- 优先保持现有目录结构、文章格式和 Hugo 配置风格。
- 文章内容以 Markdown 为主，沿用现有的 YAML front matter 字段和命名方式。
- Markdown 文件中不要编写 Hugo 模板语法或 shortcode；站内文章链接直接使用不带域名的路径（如 `/posts/...`）。
- 不要修改 `themes/PaperMod/` 中的通用主题代码来解决仅适用于本站的问题；优先使用 `layouts/`、`assets/` 或站点配置覆盖。
- 不要把 `.venv/`、`public/`、`.hugo_build.lock` 或本地工具生成的临时文件加入版本控制。
- 保留与文章对应的图片、音频等资源路径；新增文章资源优先放在 `static/imgs/` 或文章现有的资源目录中。
- 只修改与当前任务相关的文件，不要覆盖工作区中已有的未提交改动。
- **必须使用 Visual Check Skill 验证**：完成样式修改或组件创建工作后，必须阅读`.agents/skills/ui-visual-check/SKILL.md` 按照其中工作流进行 UI 检查。

## AI Agent 工作流程

如果接收到的是“写作或改写”任务，读取`.agents/skills/agile-content-architect`技能，它们是标准动作流程。

### AI 味记录与规避

记录文件：`.agents/docs/writer_logs.md`。

- **写完后先对照**：每次写作、改写或润色结束、交付之前，都要打开该文件，逐条比对正文；文中出现与已记录条目相同或高度相似的表达，一律改写掉，不得原样保留。
- **记录触发条件**：用户明确指出某句话、某个词组或某种句式“有 AI 味”时，先按要求修改文字，改完后再追加一条记录。
- **记录格式**：按下方模板追加，一次反馈一条，新条目放在对应分类末尾，不要删除历史条目。

  ```markdown
  ### YYYY-MM-DD 简短来源（如“推测解码一文润色反馈”）

  - 原句：`被指出的原文`
  - 归类：套话连接 / 空泛总结 / 过度加粗 / 机械并列 / 其他
  - 改法：`改写后的文字，或一句话说明怎么改的`
  ```

- 同一类问题重复出现时，在改法里补一句通用规则，方便下次直接避开。
- 只有当用户明确表达“有 AI 味”时才记录；用户只是调整事实或结构，不需要记录。

**特别注意**：如果接收到的是“写作或改写”任务，无需继续以下工作。

## 本地开发与验证

需要预览文章时运行：

```bash
hugo server -D
```

执行生产构建时运行：

```bash
hugo --minify
```

生产构建命令应成功完成，且重点检查：

- 新文章是否能被 Hugo 识别；
- front matter 是否有效；
- 图片、音频等资源路径是否正确；
- 中英文页面和导航是否出现异常；
- 没有误修改或提交 `public/` 构建产物。

GitHub Actions 使用 Hugo `0.125.7` 执行 `hugo --minify`，本地遇到版本相关问题时应优先使用相同版本验证。

## 样式与模板

- 站点级样式放在 `assets/css/extended/`，遵循现有 CSS 文件的组织方式。
- 页面模板和局部覆盖放在 `layouts/`，不要直接改主题文件，除非任务明确要求更新主题。
- 修改 `hugo.yml` 时保持现有语言配置、菜单、永久链接和输出格式不变，除非这些内容属于任务范围。

## SEO / GEO 内容与技术维护

### 工作原则

- SEO 是可抓取、可索引、结构清晰且信息准确；GEO 建立在这些基础上，重点是让页面主题和事实段落容易被理解与引用。不要承诺排名或 AI 引用，也不要用关键词堆砌、重复段落或虚构身份信息来“优化”。
- 开始 SEO/GEO 审计或修复前，先阅读 `.agents/skills/seo-geo-audit/SKILL.md`；静态站点流程参考 `.agents/skills/seo-geo-audit/references/adapter-static-seo-geo-workflow.md`，并按 Hugo 结构转换，不照搬 SvelteKit 的目录和构建命令。
- 中英文页面应分别提供准确的标题和摘要。站点级语言描述放在 `hugo.yml` 对应语言的 `params.description`；文章摘要使用 front matter 的 `description`。信息不足时不要编造或批量填充。
- PaperMod 已生成 title、description 回退、canonical、社交元数据及 JSON-LD。先检查构建结果再决定是否覆盖；本站专属逻辑放在 `layouts/`、`static/` 或 `hugo.yml`，不得为此直接修改 `themes/PaperMod/`。
- JSON-LD 必须与页面和可验证的作者/站点信息一致。不要重复输出主题已有的结构化数据，不要虚构作者资历、评价、评分或价格，也不要为了富媒体结果盲目添加 FAQPage。

### 索引与爬虫政策

- 当前站点政策是允许传统搜索、AI 搜索/检索和用户主动触发的爬虫；屏蔽模型训练用途的 GPTBot、ClaudeBot、CCBot、Bytespider、Applebot-Extended，以及控制 Gemini 训练用途的 Google-Extended。Google-Extended 不是搜索爬虫，也不控制 AI Overviews / AI Mode 的展示。
- 修改 `layouts/robots.txt`、robots meta 或其他索引权限前，先确认站点所有者意图。不要把训练爬虫和搜索/检索爬虫混为一类，也不要为了让审计全绿移除有意设置的 `noindex`。
- 中英文站内搜索页 `content/search.md` 与 `content/search.en.md` 应保持 `robotsNoIndex: true` 和 `sitemap.disable: true`；新增或调整其他 `noindex` 页面时，也要确认它没有进入 sitemap。
- Sitemap 只应包含真实、稳定、可索引的 canonical URL。Hugo 的根 sitemap 是语言 sitemap 索引，需同时检查 `/zh/sitemap.xml` 和 `/en/sitemap.xml`；审计工具未递归读取子 sitemap 时，应人工核对。
- `static/llms.txt` 是非官方、效果未获主流引擎确认的可选导航文件，不能替代 HTML 正文、JSON-LD、robots 或 sitemap。只放少量真实、稳定的中英文入口，页面改名后同步更新链接。

### 构建审计与人工复核

先构建干净的静态产物，再审计该目录；不要审计或修改旧的 `public/` 输出：

```bash
DEST="$(mktemp -d /tmp/seo-geo-build.XXXXXX)"
hugo --minify --destination "$DEST"
python3 .agents/skills/seo-geo-audit/scripts/geo_audit.py build \
  "$DEST" --base-url https://babyno.top/ --max-pages 500 \
  --exclude '/zh,*/page/1' -o /tmp/seo-geo-report.json
python3 .agents/skills/seo-geo-audit/scripts/geo_audit.py llms static/llms.txt
```

- 排除项对应当前 Hugo 输出中的重定向别名；若路由或别名变化，先检查生成的 HTML，确认哪些是重定向页后再调整排除规则。`--max-pages 500` 用于避免审计工具默认的 200 页上限截断当前站点。
- 当前审计脚本遇到无值的 HTML `alt` 属性时可能异常退出。此时审计不完整，不能当作通过；可在临时副本中为 alt 值增加空值保护后重跑，不要为绕过工具异常去改生成产物或静默跳过页面。
- 逐页检查首屏主题、H1、可独立理解的事实段落、数据来源与时间范围、作者可识别性及列表/表格等语义结构。`content.thin` 等启发式提示需结合页面类型判断，不要机械填充归档、分类或标签页。
- 按 `critical`、`warning`、语义问题排序修复，并保留 `unknown`、`not_checked` 的真实含义。本地构建无法验证 HTTP 状态码、响应头、重定向链、CDN/WAF、HTTPS 或真实线上爬虫访问；上线后需单独检查。

## 提交前检查

提交前查看：

```bash
git status --short
git diff --check
```

确认 diff 只包含任务相关的变更，并避免提交生成文件、编辑器配置变更和敏感信息。
