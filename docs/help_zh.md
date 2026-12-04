### 系统要求

| | 用途 | 说明 |
|---|---|---|
| **Python 3.10 – 3.13** | 必需 | [python.org](https://www.python.org/downloads/)。安装时务必勾选 **"Add python.exe to PATH"** |
| **首次启动需联网** | 安装组件 | 约 300 MB，自动安装，只需一次 |
| **API 密钥** | 正式翻译 | 来自你的 AI 服务商（GWDG/KISSKI、DeepSeek、OpenAI、Claude、通义千问等）。密钥不会被保存，每次启动后需重新粘贴 |
| **MiKTeX**（可选） | 生成 PDF | [miktex.org](https://miktex.org/download)。在 *MiKTeX Console → Settings* 中选择 *Always install missing packages on-the-fly*。不装也能用：输出 Markdown 和翻译后的图片 |

### 使用方法

1. **文件**：把文件拖进页面，或粘贴文件路径 / 文件夹路径。
2. **服务商**：选择 AI 服务商，粘贴 API 密钥，选择或直接输入模型名称。
   - **List models** 列出服务商当前提供的模型。
   - **Test connection** 用一次极小的请求检查密钥和模型是否可用。
3. **Translate**：结果保存在 DocTranslator 文件夹内的 `outputs\<文件名>_translated\`，可点 **Open output folder** 打开。

其他按钮与选项：

- **Estimate size (free)**：在花钱之前查看文档的文字量。
- **Mock (no API – test layout)**：免费试用全部流程的测试服务商。
- **Also make a bilingual PDF**：两栏对照 PDF，左栏原文、右栏译文，逐段对齐。
- **Also make an HTML translation / a bilingual HTML**：额外生成可在浏览器打开的文件——论文、扫描件和报告为整洁正文加图表卡片，幻灯片逐页显示；对照版左右并排显示原文和译文。点 **Open HTML** 打开。（可在 *Advanced → HTML layout for PDFs* 中强制选择原版式或阅读版式。）
- **PDF layout**（高级选项）：*Auto* 会把横版演示文稿当作幻灯片处理——每页保留为图片、译文排入其中，并在下方列出文字。可手动改为 *Document* 或 *Slides*。
- **Advanced options**：并行请求数、每次请求字符数、术语表、脚注、参考文献（默认保留原文）、PDF 开关、额外翻译要求。
- **Quit DocTranslator**：关闭程序。只关闭标签页时，程序仍在后台运行。

### 常见问题

| 问题 | 解决方法 |
|---|---|
| 服务商拒绝了 API 密钥 | 完整复制密钥；确认所选服务商与密钥一致 |
| 找不到模型名称 | 点 **List models** 从列表中选择 |
| 限流错误（429） | 在 Advanced options 中调低 *Parallel requests*，再点 Translate |
| 部分段落未翻译 | 再点一次 **Translate**：只会重试失败的部分 |
| "Also make a PDF" 是灰色的 | 安装 MiKTeX，先点 **Quit**，再重新启动 DocTranslator |
| 页面打不开 | 查看 `outputs\app_log.txt` |

### 隐私

- 文档只发送给你选择的 AI 服务商。
- API 密钥从不写入硬盘。
- 无遥测统计。
- 程序只在你自己的电脑上运行（`127.0.0.1`）。

完整说明见程序文件夹中的 `INSTALL.txt`。
