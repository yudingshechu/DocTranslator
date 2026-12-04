# DocTranslator

[English](README.md) | **简体中文**

**调用你选择的大语言模型翻译整份文档——正文、标题、表格以及*图片中的文字*——输出整洁的 Markdown 文件和排版好的 PDF。**

DocTranslator 是一个在本机运行的小型应用，用于翻译 **PDF、EPUB、HTML 和 Markdown/TXT** 文件，面向论文、书籍章节、研究报告等学术与专业文本。它以网页形式在你自己电脑的浏览器中运行。你只需提供任一受支持服务商的 API 密钥：GWDG/KISSKI、DeepSeek、OpenAI、Anthropic Claude、通义千问、Kimi、智谱、Gemini、OpenRouter，或本地 Ollama 模型等。文本提取、分块、提示词、图片文字回填、拼合和 PDF 排版都由程序完成。

本工具最初为把学术文本译成**中文**而编写，内置一套学术翻译规范：术语首次出现时附原文“术语（English）”、用【译注】标注原文问题、文首附译者说明。
**它同样支持译成其他语言：**在程序中可选择 English、繁體中文、日本語、Deutsch、Français，或直接输入其他语言。原文可以是模型能理解的任何语言。中文专用规范（括注原文、中文标准译名）只在目标语言为中文或日文时启用。

---

## 目录

- [功能](#功能)
- [快速开始](#快速开始)
- [使用方法](#使用方法)
- [工作原理](#工作原理)
- [支持的服务商](#支持的服务商)
- [翻译规范](#翻译规范)
- [输出文件](#输出文件)
- [命令行](#命令行)
- [配置文件](#配置文件)
- [隐私与安全](#隐私与安全)
- [局限](#局限)
- [常见问题](#常见问题)
- [分享给他人](#分享给他人)
- [项目结构](#项目结构)
- [开发](#开发)
- [致谢](#致谢)
- [许可证](#许可证)

---

## 功能

| | |
|---|---|
| **输入格式** | PDF（含文字层）、带 OCR 文字层的扫描版 PDF（JSTOR、图书馆扫描件）、无文字层的扫描页（通过视觉模型）、EPUB、HTML/XHTML、Markdown、TXT |
| **全部内容都翻译** | 正文、标题、列表、引文、表格单元格、图表标题，以及**图片中的文字**（坐标轴标题、图例、标注） |
| **图仍然是图** | PDF 中的矢量图：删除原文字，在相同位置以相同字号、颜色和角度排入译文。位图：OCR 识别文字后重绘。每张图下附“原文 → 译文”对照 |
| **幻灯片** | 自动识别演示文稿式 PDF（横版页面、满是图表和文本框）：每页保留为图片，译文直接排入页面，图片下方再列出该页标题和主要文字，便于阅读和检索 |
| **表格** | 有框线的表格转为真正的 Markdown 表格；无完整框线的表格作为图片原位翻译，保留版式 |
| **内置学术规范** | 每次请求都附带精简版学术翻译规则：忠实完整、术语统一、术语（English）首次括注、【译注】标注原文错误、中文标准译名、数学与数字不改动、参考文献保留原文 |
| **术语一致** | 使用你的术语表，并自动做一次术语提取（生成可编辑的 `terms.json`）。每次请求只附带该段文字中出现的术语 |
| **长文档、弱模型** | 文档被切成小段，每段单独调用一次模型。没有不断增长的对话历史，上下文窗口不会被占满 |
| **稳健、可续跑** | 并行请求、自动重试、遗漏片段拆小重发；每段译文都会缓存，重新运行只为缺失部分付费 |
| **期刊版式** | 单栏、双栏、三栏、侧栏和文本框（Nature、Science、PNAS、Elsevier、OUP、Annual Reviews、Springer），脚注占半页的法学期刊，工作论文，以及用浏览器“打印 → 另存为 PDF”保存的网页。页边戳记（“Downloaded from …”）、页眉和页码会被去除 |
| **公式** | 独立公式从页面截取为图片，不翻译；行内公式保持原样 |
| **两种版式** | A = 仅译文 · B = 原文段落后紧跟译文 |
| **HTML 输出**（可选） | 译文 HTML 和/或中外对照 HTML。论文、书籍、扫描件和含图表的报告采用整洁的阅读版式：段落按顺序排列，标题为章节条，每个图表和表格都以卡片形式出现，带标题（位置与原文一致）、译后图表（点击看大图）和图中文字列表；对照版逐段、逐图、逐表与原文并排。幻灯片保留原版式（原幻灯片 | 译后幻灯片） |
| **PDF 输出** | Markdown → LaTeX（ctex）→ xelatex 生成 PDF，含译者说明框、表格、图片和图下对照。可选**双语对照 PDF**：左栏原文、右栏译文，每对段落从同一高度开始；图表左右并排，公式横跨两栏 |
| **兼容任意 OpenAI 接口，并支持 Claude** | 常用服务商有预设；模型名称随时可以手动输入，**List models** 可获取当前可用模型 |
| **无需命令行** | 双击启动，桌面图标，浏览器界面，首次启动双语环境检查，内置帮助页 |
| **注重隐私** | 本地运行。API 密钥从不写入硬盘。无遥测。文档只发送给你选择的服务商 |
| **免费测试模式** | *Mock* 服务商可在不调用任何 API 的情况下跑通全部流程（提取、图片回填、PDF） |

---

## 快速开始

以下步骤针对 Windows。

### 系统要求

| 项目 | 用途 | 说明 |
|---|---|---|
| **Python 3.10 – 3.13** | 必需 | 已在 3.13 测试。下载：[python.org](https://www.python.org/downloads/)。安装时勾选 **"Add python.exe to PATH"** |
| 首次启动需联网 | 安装组件 | 约 300 MB 的 Python 组件，自动安装，只需一次（见 [`requirements.txt`](requirements.txt)） |
| **API 密钥** | 正式翻译 | 来自你选择的服务商。免费的 *Mock* 测试模式不需要 |
| **MiKTeX**（可选） | 生成 PDF | 下载：[miktex.org](https://miktex.org/download)。在 *MiKTeX Console → Settings* 中选择 **"Always install missing packages on-the-fly"**。不装也能用：输出 Markdown 和翻译后的图片。TeX Live 也可以 |

### 安装与启动

1. 下载或克隆本仓库，解压到任意位置，例如 `文档\DocTranslator`。
   如果下载的是 zip，先右键 → *属性* → 勾选 *解除锁定*，以免出现 Windows 安全提示。
2. 双击 **`DocTranslator.bat`**。
   - **首次启动：**窗口用中英文显示系统要求，检查 Python，安装所需组件；未找到 MiKTeX 时会给出提示。
   - **之后：**浏览器自动打开 `http://127.0.0.1:7860`。
3. 可选：双击 **`Create desktop shortcut.bat`** 创建桌面图标。移动文件夹后需重新运行一次。

详细的中英双语说明见 [`INSTALL.txt`](INSTALL.txt)。程序中随时可点 **📖 Help / 使用说明** 查看简要版说明（中英文）。

<details>
<summary>macOS / Linux（手动启动）</summary>

代码基本跨平台，但启动脚本、桌面快捷方式和 "Open output folder" 按钮仅适用于 Windows。

```bash
python3 -m pip install -r requirements.txt
python3 -m pip install -r requirements-optional.txt   # 可选：图片文字识别
python3 app.py                                        # 打开 http://127.0.0.1:7860
```

如需 PDF 输出，请安装 TeX Live（含 `ctex`），并确保 `xelatex` 在 PATH 中。
</details>

---

## 使用方法

1. **文件**：把一个或多个文件拖进页面，或粘贴文件路径 / **文件夹路径**（会翻译其中所有支持的文件）。大文件用路径比上传快。
2. **服务商**：选择 AI 服务商，粘贴 API 密钥，选择或直接输入模型名称。
   - **List models** 向服务商查询你的密钥可用的模型。
   - **Test connection** 用一次极小的请求检查密钥和模型，并用通俗语言解释错误。
   - 每个服务商旁有 *Get a … API key* 链接，直达申请密钥的页面。
3. **Translate**：实时显示进度。结果可直接下载，**Open output folder** 可在硬盘上打开结果文件夹。

其他控件：

| 控件 | 作用 |
|---|---|
| **Estimate size (free)** | 提取文档并报告字符数、图片数、请求次数和大致 token 数。不向服务商发送任何内容 |
| **Translate into** | 目标语言（简体中文、繁體中文、English、日本語、Deutsch、Français，或输入其他语言） |
| **Layout** | A = 仅译文 · B = 原文 + 译文，逐段对照 |
| **PDF pages** | 只翻译指定页码，例如 `1-10, 15` |
| **Also make a bilingual PDF** | `<文件名>_对照.pdf`：原文 \| 译文两栏对齐（选择版式 B 时也会自动生成） |
| **Also make an HTML translation / a bilingual HTML** | 额外生成可在任意浏览器打开的 HTML（见[输出文件](#输出文件)）。翻译完成后点 **Open HTML** 打开 |
| **PDF layout**（高级选项） | *Auto*（默认）：横版演示文稿按幻灯片处理，其他按文档处理。*Document*：重排正文，图表原位翻译。*Slides*：每页保留为译后图片并附文字 |
| **Advanced options** | PDF 版式、Base URL、视觉模型、Claude effort、源语言、并行请求数、每次请求字符数、学术规则开关、图片/表格/脚注开关、参考文献开关、术语提取、PDF 开关、术语表文件、额外翻译要求、输出文件夹 |
| **📖 Help / 使用说明** | 随时查看中英文说明 |
| **Quit DocTranslator** | 关闭程序，包括正在进行的翻译。只关闭浏览器标签页时，程序和正在进行的翻译仍在后台运行；再次双击图标即可重新打开页面 |

服务商、各服务商的模型和其他选项会自动保存。**API 密钥不会被保存**，每次启动后需重新粘贴。

---

## 工作原理

```text
 输入文件（PDF / EPUB / HTML / Markdown / TXT）
   │
   ▼
 1. 提取 ────────── 标题、段落、列表、注释、表格，
   │                以及图片和图中的每一处文字
   ▼
 2. 扫描页与图片 ── 扫描页 → 视觉模型转写
   │                位图 → RapidOCR 识别文字
   ▼
 3. 术语 ────────── 你的术语表 + 模型提取的术语 → terms.json
   │
   ▼
 4. 分块 ────────── 每块不超过 N 个字符（默认 3000），
   │                过长段落在句末切开
   ▼
 5. 翻译 ────────── 每块单独发送一次请求：
   │                规则 + 本块术语 + 简短上文 + 本块文字
   ▼
 6. 检查与重试 ──── 遗漏的片段重新发送；每条结果都缓存
   │
   ▼
 7. 拼合 ────────── 段落重新拼接，图片以译文重绘
   │
   ▼
 Markdown（含译者说明、表格、图片、图下对照） →  LaTeX  →  PDF
```

### 1. 提取

- **PDF**（[`extract_pdf.py`](doctrans/extract_pdf.py)，基于 PyMuPDF）：读取带位置和字体信息的文字层。
  - 去除页眉、页脚和页码。
  - 识别单栏或双栏，按阅读顺序排列文字。
  - 根据字号判断标题层级，识别列表、脚注和图表标题。
  - 修复断词，包括软连字符。
  - 跨栏、跨页拼接段落。
  - 根据嵌入图片和矢量图形聚类找出图片，并把附近的标注一并纳入。图中的每段文字都成为一个*标签*，记录精确位置、字号、颜色、粗细和旋转角度。
  - 有框线的表格逐格读取。
  - **分栏**根据段落的实际位置识别，因此支持单栏、双栏、三栏及侧栏。宽幅内容（标题、摘要）把页面分成若干段；每段内逐栏自上而下阅读。图表放在其在页面上的位置；横跨各栏的图表放在其上方文字之后，并带上资料来源行。
  - **脚注**：以注号开头的小字号文本块，且其下方同栏只有小字号文本时，即为脚注区的开始——即使脚注占半页（法学期刊）、字数多于正文也能识别。从上一页延续的脚注会被识别并合并。
  - **清理**：去除旋转的页边戳记（“Downloaded from …”）和浏览器打印的页眉页脚；去除词内的假空格（“go v ernment”）；从出版商字体名（“….B”）识别粗体；识别与正文同字号的编号章节标题（“2.1 Data”）；把行内链接和上标放回所在行；合并首字下沉；标题或摘要周围的框线不再被当作图表。
  - **独立公式**（以数学字体或符号排版的文本块及其“(n)”编号）渲染为图片，不翻译。
  - **横版页面**只有在连续文字很少时才视为幻灯片；打印的网页和横版报告按文档处理。
  - 没有文字层的页面标记为*扫描页*。
  - **带 OCR 文字层的扫描件**（JSTOR、图书馆下载、“可搜索 PDF”）通过整页图片上的不可见文字（渲染模式 3）识别。整页图片不再被当作图表，OCR 文字作为正文翻译。由于 OCR 逐行估计字号，程序按文本块统一字号、保持脚注完整，并识别与正文同字号的编号章节标题（如“2.1 Stalin as Dictator”）。
  - 若图中文字是图片像素、上面只是一层不可见的 OCR 文字，则按照片方式擦除重绘，而不是叠加，译文与原文不会重叠。
  - 首字下沉（“T” + “HE existence…”）会被合并；页眉页脚识别也涵盖每页重复的下载戳记（如“This content downloaded from … UTC”）及其上方的页码。
- **幻灯片**（PDF layout 为 *Auto* 且多数页面为横版，或选择 *Slides*）：重排会破坏幻灯片，因此每页作为一张图片处理。
  - 页面上的所有文字都作为图上标签。先把同一句话被折行拆开的几行合并，保证整句翻译（只有当上一行写到文本框边缘、没有结束句子、且下一行不是新的项目符号或编号时才合并）。堆叠的类别名称、图例和表格单元格保持分开，译文仍对准各自的柱形或行。
  - 幻灯片标题（靠近顶部的最大文字）作为标题；项目符号、句子和注释另在图片下方以正文形式列出。
  - 在多页重复出现的页眉、页脚和类别名称只翻译一次。
- **EPUB / HTML**（[`extract_html.py`](doctrans/extract_html.py)）：按 EPUB 阅读顺序读取，把 HTML 结构（标题、段落、列表、引文、表格、图片、脚注容器）映射为同一种块结构。
- **Markdown / TXT**（[`extract_md.py`](doctrans/extract_md.py)）：直接解析；本地图片作为图片处理。

提取结果保存为 `<文件名>_source.md`，便于核查。

### 2. 扫描页与位图

- **扫描页**以图片形式发送给*视觉模型*，先转写成 Markdown 再翻译。
- **位图**（PNG/JPG 图表、含文字的照片）用 RapidOCR 识别。若未安装 RapidOCR，则由视觉模型列出图中文字，用于图下对照。

### 3. 术语

- 从你的术语表中收集文档里实际出现的词条。
- **术语提取**：发送一次请求，附上文档样本，请模型列出 20–80 个关键术语及译法，保存为 `terms.json`。编辑后重新运行，即可强制使用你的译法。
- 之后每次翻译请求**只附带该段中出现的术语**，最多 40 条。

### 4. 分块：每块一次请求

文档按 **Characters per request**（默认 3000 字符）切块，**每块调用一次模型**，各次调用**彼此独立**：没有对话历史，无论书有多长，模型的上下文都不会累积。每次请求包含：

1. **背景规则**：精简版学术翻译规范和输出格式要求（约 3300 字符，每次请求完全相同，支持提示词缓存的服务商可以低成本复用）。
2. 本块的**术语**。
3. 约 **300 字符的上文**，仅用于衔接，不翻译。
4. **本块文字**，以编号的 `<seg id="…">` 片段发送。

超出长度的段落在句子边界切开，译完后再拼接。图表中的标签单独发送，并附上图表标题，以便短标签译得简洁、贴合语境。请求并行发送（*Parallel requests*，默认 4；GWDG 为 2）。

小模型（8B 级别）建议把 *Characters per request* 设为 1000–1500；大模型用 3000–6000 即可。

### 5. 校验、重试与缓存

- 检查每次回复是否包含所有片段编号。
- 译文长度与原文明显不符（例如上文被混进标题，或较弱的模型把相邻片段合并）时，该片段会单独重新发送。
- 遗漏或被截断的片段重新发送，每次请求减半。
- 网络错误和限流（429）自动退避重试。
- 每个已译片段都存入 `<输出文件夹>/.cache/translations.jsonl`。程序崩溃、额度用尽，或修改 `terms.json` 后重新运行，都只为缺失部分付费。
- 修改背景规则或额外翻译要求会改变缓存键，受影响的段落会重新翻译。
- 仍然失败的片段保留原文，并在译者说明和 `report.json` 中计数。

### 6. 图片回填

- **矢量图**（大多数期刊和报告 PDF；[`figures.py`](doctrans/figures.py)）：用*只删除文字的涂抹*去掉原文字，线条、柱形和颜色不受影响。译文以相同颜色、粗细和角度排入原位置，必要时缩小字号，再把该区域渲染为 PNG。
- **位图**：每个 OCR 文字框用周围背景色填充，再用中文字体绘制译文。
- **不发送翻译的内容：**数字、年份、单位和刻度标签。
- **保留的内容：**未改动的原图保存为 `images/*_orig.png`，每张图下附“原文 → 译文”对照。

### 7. 拼合与输出

- 译文放回文档结构。
- 目标语言为中日文时，术语（English）括注只保留在**全文第一次出现**处。
- [`writer.py`](doctrans/writer.py) 写出 Markdown，文首为译者说明：模型、日期、翻译范围、规范和原文质量提示。
- [`latex.py`](doctrans/latex.py) 转换为 LaTeX（ctex），用 xelatex 编译两遍。

---

## 支持的服务商

| 预设 | 默认模型 | 获取密钥 | 说明 |
|---|---|---|---|
| GWDG ChatAI (Academic Cloud) | `qwen3.5-397b-a17b` | [KISSKI LLM 服务](https://kisski.gwdg.de/en/leistungen/2-02-llm-service) | 许多德国高校用户可免费使用。限流较严，因此并行请求为 2。会去除 `<think>` 推理内容 |
| DeepSeek | `deepseek-chat` | [platform.deepseek.com](https://platform.deepseek.com/api_keys) | 无视觉模型 |
| OpenAI | `gpt-4.1` | [platform.openai.com](https://platform.openai.com/api-keys) | |
| Anthropic (Claude) | `claude-opus-5-5` | [console.anthropic.com](https://console.anthropic.com/settings/keys) | 原生 SDK，背景规则使用提示词缓存，可选 *effort* |
| Qwen / DashScope（阿里云百炼） | `qwen-plus` | [bailian.console.aliyun.com](https://bailian.console.aliyun.com/?apiKey=1) | 视觉模型：`qwen-vl-max` |
| Moonshot / Kimi | `moonshot-v1-32k` | [platform.moonshot.cn](https://platform.moonshot.cn/console/api-keys) | 无视觉模型 |
| Zhipu GLM（智谱） | `glm-4-plus` | [open.bigmodel.cn](https://open.bigmodel.cn/usercenter/apikeys) | 视觉模型：`glm-4v-plus` |
| Google Gemini | `gemini-2.5-flash` | [aistudio.google.com](https://aistudio.google.com/apikey) | 通过 OpenAI 兼容接口 |
| OpenRouter | （自行输入） | [openrouter.ai](https://openrouter.ai/keys) | 一个密钥可用多种模型 |
| Ollama（本地） | `qwen2.5:14b` | 无需 | 在你自己的电脑上运行。*Characters per request* 宜设小 |
| Custom（OpenAI 兼容） | （自行输入） | 你自己的 | 任何支持 OpenAI 聊天接口的服务器（vLLM、LM Studio、机构网关等） |
| Mock | — | 无需 | 不调用 API，返回“【译】…”，可免费测试版式、图片和 PDF |

模型名称经常变化，预设只是默认值：**可以输入任何模型名称**，或点击 **List models**。
*视觉模型*只用于扫描页，以及未安装 RapidOCR 时的位图。

---

## 翻译规范

开启 *Academic translation rules*（默认开启）时，每次请求都附带 [`doctrans/skill_prompt.md`](doctrans/skill_prompt.md)，即精简版学术翻译规范（约 1800 字符）：

- **A. 忠实完整**：不概括、不跳过、不合并、不调换顺序。
- **B. 术语统一**：同一原文术语全文只用一种译法，采用学界通行译名，不生硬直译。
- **C. 术语（English）**：技术术语、人名、机构名、法律名首次出现时括注原文。书刊名写作《书名》（*Title*）。*仅中日文目标语言。*
- **D. 【译注】**：原文明显错误或前后矛盾时，照原文翻译，并加简短的事实性说明。
- **E. 中国相关词汇**：使用标准译名（伪军、户籍、国有企业、乡镇企业等），能确认的中文引文还原原文。*仅中日文目标语言。*
- **F. 原文中的非英语术语**：保留或统一音译，首次出现时简要释义。
- **G. 不改动的内容**：引文照常翻译；数学公式、符号、数字和编号保持原样。
- **H. 参考文献**：保留原文。对应默认开启的选项 *Keep reference list / bibliography in the original*：References、Bibliography、Literaturverzeichnis、Quellen、参考文献、引用文献等标题下的全部内容（以及以此为标题的幻灯片）都不发送翻译，也能节省费用。取消勾选或使用 `--translate-references` 即可翻译参考文献，作者名、年份和页码保持原样。

编辑 `skill_prompt.md` 即可修改规则；`[CJK] … [/CJK]` 之间的内容只在目标语言为中文/日文时发送。脚注和尾注默认保留原文（勾选 *Translate footnotes / endnotes* 可翻译）。

---

## 输出文件

默认每个文档有独立的文件夹 `outputs/<文件名>_translated/`：

```
<文件名>_translated/
├── <文件名>_译文.md       译文（版式 A 或 B），文首为译者说明
├── <文件名>_译文.pdf      排版好的 PDF（需要 xelatex）
├── <文件名>_译文.tex      PDF 的 LaTeX 源文件
├── <文件名>_source.md     提取出的原文——结果有问题时先查看它
├── <文件名>_译文.html      HTML 译文（可选）
├── <文件名>_对照.html      中外对照 HTML：原文 | 译文（可选）
├── <文件名>_对照.pdf       双语对照 PDF：两栏对齐（可选；版式 B 时自动生成）
├── html_pages/            HTML 使用的页面背景图（PDF 原版式）
├── images/                翻译后的图片 + 未改动的原图（*_orig.png）
├── terms.json             术语提取得到的文档术语表（可编辑）
├── report.json            token 用量、请求次数、失败数、警告、耗时
└── .cache/                已译片段（删除后全部重新翻译）
```

程序的下载列表还提供整个文件夹的 ZIP。

**关于 HTML 文件**：统一采用报刊对照页的样式——蓝色强调条的页首（来源行、蓝色的原文和译文标题），大号易读字体，工具栏可切换“对照 / 仅译文 / 仅原文”并调整字号（浏览器会记住设置）、可折叠的译者说明、栏头（*原文 | 译文*），然后逐段对照：左为原文，右为暖色底的译文；标题显示为通栏的章节条，访谈提问（加粗，或以“？”结尾的短段落）以红色斜体突出。支持浅色/深色模式，窄屏自动变为单栏。
- *阅读版式*（除幻灯片外的默认版式——论文、双栏文章、扫描件、书籍、含图表的报告，以及 EPUB/HTML/Markdown）：单栏整洁排版；图表和表格以卡片形式出现在正文对应位置，标题按原文置于上方或下方，译后图表可点击查看大图，图中文字的“原文 → 译文”列表可展开，资料来源和注释以小字显示。对照版逐段、逐图、逐表与原文并排。
- *原版式*（幻灯片的默认版式；其他 PDF 可在 *Advanced options → HTML layout for PDFs* 中选择）：每页保持原尺寸和设计。背景是原页面，只去掉了已翻译的文字（线条、颜色、图片、页码保留）；译文作为真正的文字放在原来的文本框中，并在浏览器里自动缩小字号直到放得下；翻译后的图表和幻灯片覆盖在原位置。对照版把原页面和译文页面左右并排。最适合幻灯片和单栏设计页面；双栏论文和扫描件用阅读版式更易读。
- 窄屏上两栏会上下排列。HTML 文件引用旁边的 `images/` 和 `html_pages/` 文件夹，请保持文件夹完整（或分享 ZIP）。

---

## 命令行

网页界面是主要用法，但所有功能也可以在终端中使用：

```powershell
$env:GWDG_API_KEY = "..."                      # 或 DOCTRANS_API_KEY，或 --api-key
python -m doctrans paper.pdf --preset "GWDG ChatAI (Academic Cloud)"
python -m doctrans book.epub --preset DeepSeek --layout B --chunk-chars 2000
python -m doctrans report.pdf --pages 1-20 --target English --no-pdf
python -m doctrans paper.pdf --estimate                                # 只估算文字量，不调用 API
python -m doctrans paper.pdf --preset "Mock (no API – test layout)"    # 免费试运行
```

参数：`--preset --provider --base-url --api-key --model --vision-model --target --source --pages --layout {A,B} --glossary --instructions --concurrency --chunk-chars --out --no-figures --no-legend --no-tables --no-term-pass --no-pdf --no-brackets --no-academic-rules --translate-notes --translate-references --pdf-mode --html --html-bilingual --html-layout {auto,page,reading} --pdf-bilingual --estimate`。详见 `python -m doctrans --help`。

---

## 配置文件

| 文件 | 用途 |
|---|---|
| `%USERPROFILE%\.doctrans\settings.json` | 上次使用的服务商、各服务商的模型和选项。**从不包含 API 密钥** |
| [`doctrans/skill_prompt.md`](doctrans/skill_prompt.md) | 每次请求附带的背景翻译规则 |
| [`doctrans/glossary.md`](doctrans/glossary.md) | 默认术语表：Markdown 表格 `\| English \| 中文 \|`。也可在 *Advanced options* 中选择任意 `.md` 表格、`.csv`/`.tsv`（原文,译文）或 `.json`（`[{"source","target"}]`） |
| `outputs/<文件名>_translated/terms.json` | 单个文档的术语表。编辑后重新运行 |
| [`doctrans/config.py`](doctrans/config.py) | 服务商预设（Base URL、默认模型、密钥链接） |

---

## 隐私与安全

- **本地运行**：程序只监听 `127.0.0.1`，即你自己的电脑，网络上的其他设备无法访问。
- **你的文档**只按上述分块方式发送给你选择的服务商。使用 *Mock* 或本地 Ollama 模型时，没有任何内容离开你的电脑。
- **API 密钥从不写入硬盘。**程序运行期间密钥只保存在内存中（切换服务商再切回时仍在），点击 *Quit* 后即消失。设置文件、缓存、`report.json`、日志和输出文件中都没有密钥。错误信息中的密钥会被替换为 `[key hidden]`，浏览器也会被要求不保存密钥。你自己设置的环境变量（如 `GWDG_API_KEY`）只会被读取，不会被复制到任何地方。
- **无遥测**：已关闭 Gradio 使用统计、版本检查以及 Hugging Face Hub 遥测。唯一的对外连接是发往你所选服务商的请求（以及你在 MiKTeX 中允许的组件下载）。
- 费用由服务商向你自己的账户收取。建议先用 **Estimate size** 估算。

---

## 局限

- **幻灯片模式**保留了版式，但主要文字会出现两次（图片中和图片下方）。文字很密的幻灯片，图中译文字号会较小，请以图片下方的文字为准。幻灯片中照片或截图里的文字不翻译。版式类似幻灯片的竖版报告，可能需要手动选择 *PDF layout → Slides*。
- **PDF 结构靠推断**：根据字体和位置判断结构。三栏及以上、侧栏、首字下沉、封面、杂志式排版等特殊版式可能顺序错乱或被误判为图片。请检查 `<文件名>_source.md`。
- **无文字层的扫描版 PDF** 需要支持图像的模型，质量取决于模型；整页没有本地 OCR。*带* OCR 文字层的扫描件按该文字层翻译，因此原文的 OCR 错误（错认的词、串栏）会带入译文；这类扫描件中的表格和图表仍是页面图片的一部分，不会翻译。
- **数学公式**：独立公式保留为图片（不可编辑、不翻译）；句子中的行内公式保留为提取出的文字。未使用数学字体或符号排版的公式可能无法识别。
- **特殊版式**仍可能出错（复杂的杂志版面、带页码的目录、单独成栏的参考文献编号）。请检查 `<文件名>_source.md`；每发现一种新的出错情况，都应在 `tests/test_layouts.py` 中补充测试。
- **文字密集的图片**：译文比原标签长很多时会缩小字号；图下对照始终给出完整译文。
- **位图 OCR**：RapidOCR 对中英文识别最好，位图中的德文变音字母、重音字母可能识别错误（模型通常仍能理解）。PDF 矢量图不受影响。
- **无完整框线的表格**作为图片翻译，不是可编辑的表格。
- **脚注**靠启发式识别，某些版式中脚注可能混入正文，或反之。
- **机器翻译**：输出是供学者核对的初稿，不是可直接出版的译文。较弱的模型可能忽略括注或【译注】规范，或在不同分块之间译法不一。术语提取和术语表能减少、但无法完全消除这些问题。
- **跨块上下文**只有约 300 字符的上文。跨块的代词或指代可能不如单次长请求译得好。
- **限流**：GWDG 等服务商每分钟允许的请求很少，长书需要较长时间；请求会自动重试。
- **HTML 原版式**（幻灯片默认，其他 PDF 可手动选择）把每段译文放回原来的文本框：译文明显比原文长时字号会缩小（最低约 45%）；跨页的段落按原比例在附近的标点处拆开。字体使用浏览器的无衬线字体，而不是 PDF 原字体。
- **格式**：暂不支持 DOCX、PPTX 和图片作为输入，请先转为 PDF 或 HTML。输出为 Markdown/PDF，不是 DOCX。
- **平台**：启动脚本、桌面快捷方式和 *Open output folder* 仅适用于 Windows。macOS/Linux 请用 `python3 app.py` 启动。
- **PDF 输出**需要带 `ctex` 的 TeX 发行版。中文字体来自操作系统（Windows：微软雅黑 / 宋体）。

---

## 常见问题

| 问题 | 解决方法 |
|---|---|
| 提示找不到 Python | 安装 Python 3.10–3.13，勾选 *Add python.exe to PATH*，再重新启动 |
| 组件安装失败 | 检查网络 / VPN / 代理，再次双击 `DocTranslator.bat` |
| 页面打不开 | 查看 `outputs/app_log.txt`。若 7860 端口被其他程序占用，请关闭该程序 |
| 服务商拒绝了 API 密钥 | 完整复制密钥；确认所选服务商与密钥一致 |
| 找不到模型名称 | 点 **List models** 从列表中选择，或输入准确的名称 |
| 限流 / 429 错误 | 在 Advanced options 中调低 *Parallel requests*。已完成的段落有缓存，直接重新运行即可 |
| 部分段落未翻译 | 再点一次 **Translate**：只会重试失败的部分 |
| *Also make a PDF* 是灰色的 | 未找到 MiKTeX/xelatex。安装后先点 **Quit**，再重新启动 DocTranslator |
| PDF 生成卡住或失败 | MiKTeX → Settings → *Always install missing packages on-the-fly*；查看 `<文件名>_译文.log` |
| 文字顺序错乱 / 出现奇怪的“图片” | PDF 版式特殊：查看 `<文件名>_source.md`；尝试只译部分页码；或先把 PDF 转为 HTML/EPUB |
| 想再次显示首次启动说明 | 删除程序文件夹中的 `.first_run_done` |

---

## 分享给他人

- **通过 GitHub**：对方克隆或下载本仓库，按[快速开始](#快速开始)操作即可。
- **打包成小 zip**：双击 `tools\Make share package.bat`，在程序文件夹旁生成 `DocTranslator_share_<日期>.zip`（约 100 KB），包含程序、内置术语表和 `INSTALL.txt`。你的输出、缓存和设置不会被打包；如果有个人文件混入，打包会自动中止。

对方首次启动时，双语系统要求界面会引导完成其余步骤。

---

## 项目结构

```
DocTranslator/
├── DocTranslator.bat            启动脚本：首次启动检查、安装组件、启动程序
├── Create desktop shortcut.bat  创建桌面图标（调用 .ps1）
├── app.py                       网页界面（Gradio）：布局、事件、退出、帮助
├── INSTALL.txt                  中英双语安装与使用说明（程序帮助面板中有简要版）
├── requirements.txt             必需的 Python 组件
├── requirements-optional.txt    RapidOCR（位图文字识别）
├── assets/icon.ico
├── docs/                        启动脚本和程序帮助面板使用的双语文本
├── tools/make_package.py        生成分享用 zip
├── tests/test_layouts.py        基于合成 PDF 的回归测试（无需 API）
└── doctrans/                    翻译引擎（可脱离界面单独使用）
    ├── pipeline.py      流程编排：提取 → OCR/转写 → 收集 → 翻译 → 写出 → PDF
    ├── extract_pdf.py   PDF → 块（分栏、标题、注释、表格、图片及标签）
    ├── extract_html.py  EPUB / HTML → 块
    ├── extract_md.py    Markdown / TXT → 块
    ├── figures.py       OCR、矢量图文字涂抹与排版、位图重绘
    ├── translator.py    提示词、术语提取、分批、并行请求、重试、缓存、括注去重
    ├── budget.py        分块：块大小、按句切分
    ├── skill_prompt.md  精简版学术翻译规则（每次请求附带）
    ├── glossary.md      默认术语表
    ├── llm.py           Anthropic + OpenAI 兼容 + Mock 接口、模型列表、错误提示、密钥遮蔽
    ├── writer.py        Markdown 输出 + 译者说明
    ├── latex.py         Markdown → LaTeX → PDF
    ├── config.py        设置、服务商预设、设置文件（不含密钥）
    ├── models.py        数据类（Document、Block、Figure、Label）
    └── cli.py           命令行
```

---

## 开发

```powershell
python -m pip install -r requirements.txt -r requirements-optional.txt
python app.py                                                     # 带控制台输出的界面
python -m doctrans sample.pdf --preset "Mock (no API – test layout)" --pages 1-3
```

- **Mock** 服务商可以在没有 API 密钥、不花钱的情况下测试完整流程：提取、图片回填、分块、拼合和 PDF。
- **回归测试**：`python tests/test_layouts.py`（或 `python -m pytest tests`）。每个测试为一种曾经出错的版式生成小型合成 PDF——带 OCR 层的扫描页、文本框越过页面中线的双栏、幻灯片、图中折行文字与图例/类别、首字下沉、模型异常回复、含 HTML 的完整流程——并检查结果。遇到新的出错文档类型时，请补充对应测试。
- 每次运行都会写出 `<文件名>_source.md`（提取结果）和 `report.json`（请求、失败、警告），调试提取效果时先看这两个文件。
- 添加服务商：在 [`config.py`](doctrans/config.py) 的 `PRESETS`（可选 `KEY_URLS`）中加一项即可。任何 OpenAI 兼容接口都无需改代码。

版本历史见 [CHANGELOG.md](CHANGELOG.md)。

---

## 致谢

本项目基于 [PyMuPDF](https://pymupdf.readthedocs.io/)（PDF 读取、涂抹与渲染）、[Gradio](https://www.gradio.app/)（网页界面）、[RapidOCR](https://github.com/RapidAI/RapidOCR)（OCR）、[Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) 和 [lxml](https://lxml.de/)（EPUB/HTML）、[Pillow](https://python-pillow.org/)、[OpenAI](https://github.com/openai/openai-python) 与 [Anthropic](https://github.com/anthropics/anthropic-sdk-python) Python SDK，以及 [ctex](https://ctan.org/pkg/ctex) / XeLaTeX 排版。

---

## 许可证

DocTranslator 自身的代码以 [MIT 许可证](LICENSE)发布。

它安装的依赖组件保留各自的许可证。特别是 **PyMuPDF 采用 AGPL-3.0 许可**（或 Artifex 的商业许可）。按原样使用 DocTranslator（用 pip 安装依赖后运行）没有问题。如果你把 DocTranslator 与 PyMuPDF **捆绑再分发**（例如打包成单个安装程序或可执行文件），或把修改后的版本作为网络服务提供给他人，该组合分发须遵守 PyMuPDF 的 AGPL 条款。
