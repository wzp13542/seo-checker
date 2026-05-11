---
name: seo-checker
description: 用于对产品页面进行SEO诊断分析的skill。当用户上传WEB端/M站/不同语言版本的HTML源码（含Chrome view-source保存的源代码视图），并希望检查SEO问题、做SEO诊断、分析页面SEO情况、对比不同版本的SEO一致性，或要求出具SEO体检报告/SEO优化建议时，使用此skill。覆盖三大维度：技术SEO（title/meta/canonical/hreflang/viewport/Open Graph等）、结构化数据（JSON-LD/Microdata Schema.org）、内容质量（H标签层级/图片alt/可索引性/关键词分布），并能检测Vue/React SPA框架的客户端meta重复注入风险。即使用户只说"看下这个页面SEO怎么样""帮我分析下首页代码""检查我们站的SEO"这类含糊表述,或上传了view-source视图保存的HTML,只要附带了HTML文件就触发本skill。
---

# SEO Checker — 页面SEO诊断分析

## 这个skill做什么

接收用户上传的WEB端和/或M站HTML源码（渲染后的静态HTML），产出一份**详细的SEO诊断报告**，覆盖技术SEO、结构化数据、内容质量三大维度，并在两端都上传时做一致性对比，最终按修复优先级给出可执行建议。

## 核心原则

1. **先用脚本提取，再让模型分析**。HTML元素提取这种确定性任务交给 `scripts/extract_seo_data.py`（基于BeautifulSoup），避免漏标签或对DOM结构产生幻觉。模型只负责基于结构化数据写分析和建议——这是模型擅长的部分。

2. **每个问题都要"现状+原因+建议+示例代码"四件套**。用户要的是完整报告，不是问题清单。说"title太长"没用，要说"当前72字符，超出Google搜索结果显示的60字符限制约12字符，会被截断为'…'，建议改为：[具体改写示例]"。

3. **WEB和M站一定要做一致性对比**。两端SEO不一致是非常常见且严重的问题——canonical指错方向、hreflang缺自引用、title/description不匹配会直接导致索引混乱。如果用户两端都上传了，对比必须独立成章。

4. **按优先级给修复建议，不要平铺所有问题**。最后一定有一节"优先级修复路线图"，按 🔴严重 / 🟠重要 / 🟡建议 三档分类，让用户知道先改什么。

---

## 工作流程

### Step 1: 识别上传的文件

查看 `/mnt/user-data/uploads/` 下的所有HTML文件。根据文件名、目录结构或页面内容自行判断每个文件代表什么场景。本skill支持的对比场景包括：

- **WEB vs M站**（最常见）：识别线索见下
- **多语言对比**（ja vs zh vs en 等）：根据URL路径、`<html lang>`、文件名中的语言代码判断
- **单页面诊断**：只传一个文件时跳过对比章节

**WEB / M站 识别线索**：

- 文件名：`pc.html` / `web.html` / `desktop.html` → WEB；`m.html` / `mobile.html` / `wap.html` → M站
- viewport meta：M站通常有 `width=device-width, initial-scale=1`
- 域名/canonical：URL包含 `m.` 子域名通常是M站

**view-source格式自动识别**：脚本会自动识别 Chrome "查看源代码"页面保存的HTML（特征是文件中含 `<table class="line-wrap">` 和大量 `<td class="line-content">`）。这种文件的真实HTML是被转义后嵌入表格中显示的，脚本会自动反向解码。如果你拿到的JSON中 `decoded_from_view_source: true`，说明发生了解码——可以在报告附录中提示用户。

如果识别不明确，直接询问用户。

### Step 2: 运行提取脚本

对每个HTML文件运行：

```bash
python /path/to/skill/scripts/extract_seo_data.py <path-to-html> > /tmp/seo_<which>.json
```

脚本会输出包含以下结构的JSON：

- `meta`: title, description, keywords, robots, viewport, charset, lang, canonical, hreflang列表, og:*, twitter:*
- `structured_data`: JSON-LD块列表（已解析）、Microdata、RDFa
- `headings`: H1-H6的层级结构和文本
- `images`: 所有img标签的src、alt、loading属性
- `links`: 内部链接、外部链接、nofollow链接统计
- `indexability`: noindex检测、display:none/aria-hidden包裹的内容、iframe数量
- `text_stats`: 文本字数、文本/HTML比例、可见文本预览
- `technical`: favicon、sitemap引用、preload/preconnect、AMP标记

如果脚本不在已知路径，先 `find` 一下：

```bash
find / -name "extract_seo_data.py" -path "*/seo-checker/*" 2>/dev/null
```

### Step 3: 基于提取数据分析

读取JSON后，按下面的"检查清单"逐项判断。**不要重新去解析HTML**，所有事实都来自JSON——这样保证一致性，也方便用户日后定位。

### Step 4: 生成报告

按下面的"报告结构"输出。报告以Markdown文件形式保存到 `/mnt/user-data/outputs/seo-report.md`，然后用 `present_files` 呈现给用户。

如果用户明确要Word/PDF版本，再用对应skill转换；默认Markdown即可。

---

## 检查清单（每项=一个分析单元）

### A. 技术SEO（12项）

| # | 检查项 | 判定标准 |
|---|--------|----------|
| A1 | `<title>` 标签 | 必须存在；30-60字符；包含核心关键词；不重复堆砌 |
| A2 | Meta description | 必须存在；120-160字符；自然语言；包含关键词但不堆砌 |
| A3 | Meta keywords | 现代搜索引擎已忽略，但堆砌过多反而可能被识别为垃圾。建议精简或删除 |
| A4 | Meta robots | 检查是否误设noindex/nofollow；生产页面应为index,follow |
| A5 | Canonical | 必须存在；URL绝对路径；不自指错误页；M站应canonical到WEB或相互alternate |
| A6 | Hreflang | 多语言/多区域站必备；自引用必须；x-default建议；**语言代码必须是合法ISO（zh-CN而非zh-ch；en-US而非en-EN；常见错误要重点查）** |
| A7 | Viewport | M站必备 `width=device-width, initial-scale=1`；WEB端响应式也建议 |
| A8 | Charset | 应为utf-8；位置应在 `<head>` 前1024字节内 |
| A9 | `<html lang>` | 应明确声明语言，如 `lang="zh-CN"`、`lang="en"` |
| A10 | Open Graph | og:title / og:description / og:image / og:url / og:type 至少齐全；多语言站要检查og:url是否跟随当前语言（常见bug：所有语言版的og:url都指向默认语言） |
| A11 | Twitter Card | twitter:card / twitter:title / twitter:description / twitter:image |
| A12 | **SPA框架重复注入风险** | 检查JSON的 `technical.framework_hints.vue_meta_marked_tags` 字段。如果>0，说明Vue+vue-meta或类似框架在SSR/预渲染时已注入了带 `data-vue-meta="true"` 的标签。如果未配置 `vmid` 或 `ssrAttribute`，客户端hydration会再注入一遍，导致DOM中出现2套标签（canonical/og/description重复）。这是真实场景常见且严重的问题，必须在报告中提示并给出修复建议（refreshOnceOnNavigation + vmid配置） |

### B. 结构化数据（6项）

| # | 检查项 | 判定标准 |
|---|--------|----------|
| B1 | JSON-LD存在性 | 至少有1个JSON-LD脚本；JSON可被正常解析 |
| B2 | Schema类型匹配 | 类型应符合页面内容（电商页→Product/Offer；文章页→Article/NewsArticle；首页→WebSite/Organization；列表页→ItemList；行情/数据页→WebPage+BreadcrumbList+FAQPage常组合） |
| B3 | 必填字段 | 根据Schema类型校验Google富片段必填字段（Product需要name/image/offers；Article需要headline/datePublished/author等） |
| B4 | 内容一致性 | 结构化数据中的内容（如价格、标题、作者）需与页面可见内容一致，否则可能被判作弊 |
| B5 | **多语言内容切换** | **多语言站重点查**：每个语言版本的JSON-LD中的name/url/inLanguage/面包屑item名称等必须按当前locale切换。常见严重bug：所有语言版本的JSON-LD都是同一份（通常是默认语言的硬编码）。这会让Google富片段在非默认语言页面展示错语言内容 |
| B6 | 多类型共存 | 如果有多个JSON-LD块，类型之间应合理（避免冲突的Product/Article同时声明）|

参考：Google富片段文档 https://developers.google.com/search/docs/appearance/structured-data

### C. 内容质量（6项）

| # | 检查项 | 判定标准 |
|---|--------|----------|
| C1 | H1唯一性 | 应有且仅有1个H1；包含页面核心关键词 |
| C2 | H标签层级 | H2-H6按层级递进，不跳级（不要H1直接跳H3）；不滥用 |
| C3 | 图片alt | 内容图片必须有alt描述；装饰图可空alt（`alt=""`）；不要堆砌关键词 |
| C4 | 可索引性 | 关键内容不应被 `display:none` / `visibility:hidden` / `aria-hidden` 包裹；不依赖JS动态注入核心内容 |
| C5 | 文本/HTML比例 | 健康范围15%-70%；过低（<10%）表示内容稀薄或代码冗余；过高（>80%）罕见但可能是纯文本页 |
| C6 | 内部链接 | 至少有内部链接形成爬虫路径；锚文本应描述性强，避免大量"点这里""更多" |

### D. WEB vs M站一致性（仅两端都上传时；6项）

| # | 检查项 | 判定标准 |
|---|--------|----------|
| D1 | Title/Description | 两端应一致或语义等价；不一致会让搜索引擎困惑 |
| D2 | Canonical指向 | M站应canonical到对应WEB URL；WEB可alternate到M站（rel="alternate" media="...") |
| D3 | Hreflang一致 | 两端hreflang集合应一致 |
| D4 | 结构化数据 | 两端Schema类型、关键字段应一致；M站不能"偷工减料"省略 |
| D5 | H标签结构 | H1文本应一致；H2-H6骨架一致 |
| D6 | 核心内容覆盖 | M站不应缺失WEB有的核心内容（如商品参数、文章正文段落） |

---

## 报告结构

**严格按这个结构输出**，保存为 `/mnt/user-data/outputs/seo-report.md`：

```markdown
# SEO 诊断报告

> 检查对象：[WEB端 + M站 / WEB端 / M站]
> 检查时间：[YYYY-MM-DD]
> 检查范围：技术SEO / 结构化数据 / 内容质量 [+ WEB-M站一致性]

## 一、执行摘要

**总体评分：[X / 100]**

| 维度 | 得分 | 状态 |
|------|------|------|
| 技术SEO | X/40 | 🟢/🟡/🔴 |
| 结构化数据 | X/20 | 🟢/🟡/🔴 |
| 内容质量 | X/25 | 🟢/🟡/🔴 |
| 两端一致性 | X/15 | 🟢/🟡/🔴 |

**关键发现**：
- 🔴 严重问题 X 个
- 🟠 重要问题 X 个
- 🟡 建议优化 X 个

**TOP 3 必修问题**：
1. [一句话描述问题 + 影响]
2. ...
3. ...

---

## 二、WEB端SEO详细分析

### 2.1 技术SEO（A1-A11）

#### A1. Title 标签 [🟢 通过 / 🟡 待优化 / 🔴 严重]

**当前值**：`<title>实际内容</title>` （X 字符）

**判定**：[简明结论，1-2句]

**问题分析**：[为什么这是问题，对SEO的具体影响]

**修改建议**：

```html
<!-- 修改前 -->
<title>当前的title</title>

<!-- 修改后 -->
<title>建议的title示例</title>
```

[如果是🟢通过，省略"修改建议"，只保留"判定"+一句话点评]

---

[A2-A11 同样格式逐项展开]

### 2.2 结构化数据（B1-B5）
[同样格式]

### 2.3 内容质量（C1-C6）
[同样格式]

---

## 三、M站SEO详细分析

[与第二节同样结构，针对M站分析]

---

## 四、WEB端与M站一致性对比

[D1-D6 逐项；每项明确给出两端的实际差异和修复方向]

| 对比项 | WEB端 | M站 | 一致性 |
|--------|-------|-----|--------|
| Title | ... | ... | ✅/❌ |
| ... | ... | ... | ... |

---

## 五、优先级修复路线图

### 🔴 立即修复（影响索引/排名的硬伤）

1. **[问题标题]**
   - 位置：[WEB / M站 / 两端]
   - 修改：[简明指令 + 代码片段]
   - 预期收益：[一句话]

### 🟠 近期修复（影响展现/点击）
[同样格式]

### 🟡 长期优化（锦上添花）
[同样格式]

---

## 附录：检查依据

本报告基于以下提取数据：
- `seo_web.json`（共 X 项检查点）
- `seo_m.json`（共 X 项检查点）

参考标准：
- Google Search Central 文档
- Schema.org Vocabulary
- W3C HTML Living Standard
```

---

## 评分规则

- **技术SEO（40分）**：每项基础3-4分，A1/A2/A5（title/desc/canonical）权重稍高
- **结构化数据（20分）**：B1=4，B2=4，B3=6，B4=4，B5=2
- **内容质量（25分）**：C1=5，C2=4，C3=5，C4=5，C5=3，C6=3
- **两端一致性（15分）**：每项2-3分

状态判定：
- 🟢 全部通过或只有1-2项 🟡 → 该维度状态 🟢
- 至少1项 🔴 或 ≥3项 🟡 → 该维度状态 🟡
- ≥2项 🔴 → 该维度状态 🔴

---

## 边界与注意事项

1. **不擅自做的事**：不真实抓取网络页面（用户上传什么就分析什么）；不评估页面访问速度（Core Web Vitals本skill不覆盖——需要真实浏览器测量）；不做关键词排名预测；不做竞品对比。

2. **遇到JS渲染页面**：如果HTML中 `<div id="app"></div>` 是空的、核心内容靠JS注入，明确告诉用户："当前HTML是未渲染的SPA骨架，搜索引擎爬虫看到的内容与此一致，建议改用SSR或预渲染。如果你要分析的是浏览器渲染后的实际DOM，请用 Chrome DevTools 复制 'Outer HTML' 后再上传。"

3. **如果脚本运行失败**：fallback到直接阅读HTML——但要明确说明"由于提取脚本失败，本次分析为模型直读，可能存在遗漏，建议用户重试"。

4. **代码示例要可直接用**：建议中的代码片段不要写 `<!-- 你的内容 -->` 这种占位符，应当基于用户实际内容写出可粘贴的版本。

5. **避免常见错误**：
   - 不要混淆 `meta description` 长度的中英文计数（中文一个字≈2字符显示宽度，Google通常按像素宽度截断，约70中文字符或160英文字符）
   - 不要把 `rel="alternate" hreflang="x-default"` 当成必选项（虽然推荐，但缺失不是错误）
   - 不要因为页面没有 `keywords` meta 就扣分（现代SEO已忽略）

