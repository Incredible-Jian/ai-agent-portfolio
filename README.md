# AI Agent Portfolio · AI 应用开发作品集

三个可以在本机运行的 AI 应用，分别解决工具调用、知识检索、人工审核三个问题。使用 Python、FastAPI、LangGraph 和 LangChain 开发。安装好依赖和中文向量模型后，默认演示无需 API Key。

[观澜 · 云资源问数](ops_agent/)　·　[讯迹 · 新闻 RAG](news_rag/)　·　[墨尺 · 简历审核](resume_agent/)　·　[课程与源码对照](docs/项目学习路线.md)

[![观澜 · 云资源分析界面](docs/ops.png)](ops_agent/)

| [讯迹 · 新闻检索与评测](news_rag/) | [墨尺 · 简历原文核对](resume_agent/) |
| --- | --- |
| [![讯迹预览](docs/news.png)](news_rag/) | [![墨尺预览](docs/resume.png)](resume_agent/) |

## 项目概览

| 项目 | 现场可以演示什么 | 入口 |
| --- | --- | --- |
| 观澜 · 云资源问数 Agent | 从自然语言生成受约束的查询参数，比较主机并追查连续超限窗口 | [本地页面](http://127.0.0.1:8765/ops/) · [工具与流程](ops_agent/README.md) |
| 墨尺 · 简历证据助手 | 识别实践与技能清单的区别，暂停工作流，恢复后只整理本人确认的原文 | [本地页面](http://127.0.0.1:8765/resume/) · [实现详解](resume_agent/README.md) |
| 讯迹 · 新闻 RAG | 限定历史日期，比较三种召回策略，核对引用并复现失败样本 | [本地页面](http://127.0.0.1:8765/news/) · [实现与评测](news_rag/README.md) |

本地页面和 [API 接口定义](http://127.0.0.1:8765/openapi.json) 需要先启动服务。GitHub 上可以直接查看上方截图、各项目的设计说明及[逐题评测记录](news_rag/evaluation.json)。

## 验证结果

- **观澜**　3 台模拟主机、7 天共 6,048 条记录。CPU 在 85% 阈值下能复现一次短时尖峰和一段持续超限。
- **讯迹**　15 篇内置摘要、40 道标注题。补充组的 10 道可答题中，BGE 的 Recall@3 为 95%，RRF 为 80%。[查看评测口径和失败样本](news_rag/README.md)。
- **墨尺**　重新打开 SQLite 连接可恢复人工审核节点。测试覆盖重复提交、证据编号越界、未确认字段隔离及模型新增数字时的回退。
- **工程验证**　38 项 pytest 测试通过。另附桌面与手机视口下的 Playwright 流程测试。

## 启动

Windows 双击 `start.cmd`，浏览器会打开观澜。右上角可以切换到另外两个应用。已运行时再次双击会打开现有服务。可在其终端窗口按 Ctrl+C 停止。后台演示结束时也可双击 `stop.cmd`，它只检查本项目虚拟环境启动的本机 8765 端口服务。请等当前操作完成后再停止。

请先安装 Python 3.12。仓库不包含虚拟环境及模型权重。首次安装需要联网下载依赖和约 24 MB 的模型文件。启动器会核对 SHA-256。不要复制旧电脑的虚拟环境。

手动启动与测试可在项目根目录的 PowerShell 里执行。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m news_rag.fetch_model
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8765 --no-access-log
```

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m news_rag.evaluate
```

第二条命令重新生成 [逐题评测记录](news_rag/evaluation.json)。浏览器测试脚本为 `tests/browser.cjs`，需额外安装 Node.js、Playwright 及 Chrome，启动服务后执行 `node tests/browser.cjs`。它会将页面截图保存到 docs/，请使用干净的演示数据目录启动服务，避免将私人资料写入截图。

## 生成模型可选

默认离线运行。观澜通过规则解析问题，使用同一组 LangChain 工具和条件路由。中文向量来自本机 ONNX 推理。墨尺按原文整理并从问题库选择追问，讯迹显示有来源的原文片段。三个页面都会标出当前模式。

要启用生成，在新 PowerShell 窗口配置兼容 OpenAI Chat Completions、支持 JSON mode 的模型。观澜的模型模式还需要支持原生工具调用。以下示例改用 8766 端口，可与默认服务共存。使用已获授权的服务，按实际提供商填写服务地址和模型名。密钥以隐藏输入读取，避免写进命令历史或项目文件。

```powershell
$env:STUDIO_BASE_URL = Read-Host '模型接口地址，包含服务商要求的版本路径'
$env:STUDIO_MODEL = Read-Host '模型名称'
$env:STUDIO_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host '密钥' -AsSecureString)).Password
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8766 --no-access-log
```

打开 [增强版观澜](http://127.0.0.1:8766/ops/)、[增强版墨尺](http://127.0.0.1:8766/resume/) 或 [增强版讯迹](http://127.0.0.1:8766/news/)，勾选模型选项后才会调用。提供商可能收费。观澜发送问题、必要的历史查询参数及工具定义。墨尺只发送已确认的材料编号与文字，讯迹发送问题和通过筛选的候选资料。生成失败会回退原文。测试使用本地模拟服务，未验证任何付费供应商的真实输出质量。

一次只用一个服务修改同一份资料。如需隔离，在启动另一个服务前设置 `$env:STUDIO_DATA = "$PWD\.runtime\alternate"`。同一服务按单进程运行。

## 数据与边界

- 本地单人演示工具，只监听本机，不提供账户鉴权。不要直接暴露到公网。
- `.runtime/ops-v1.sqlite` 通过固定随机种子生成模拟时间序列，不含真实主机或企业业务数据。
- `.runtime/review.sqlite` 保存核对记录，浏览器只保存当前任务编号。清空按钮删除该任务的检查点，未提交的勾选和补充文字在刷新时会丢失。若丢失浏览器记录，数据库里仍可能留有历史内容。手机号、常见邮箱和身份证号做了规则遮盖，姓名、地址等仍需自行检查。
- `.runtime/articles.json` 存放用户新增文章。内置 [15 篇历史公告摘要](news_rag/archive.json) 各自附有原始发布链接。页面不抓取新闻，不自动访问用户录入的网址。
- 中文向量模型采用 [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) 的 [Xenova ONNX 量化版本](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)。下载版本和校验值见 [fetch_model.py](news_rag/fetch_model.py)。
- 项目根据 [B 站课程分集目录](https://www.bilibili.com/video/BV1wasv6vEMe/) 选题。参考第 21 集简历助手、第 45–62 集混合检索与评测、第 86 集 SQL 智能体、第 119–120 集人工介入和第 134–155 集 LangGraph。实现、界面与测试自行编写，未使用课程源码。

## 文件导航

| 文件 | 用途 |
| --- | --- |
| app.py、common.py | 三个 FastAPI 路由、模型配置与 LangChain 结构化输出 |
| embeddings.py | BGE 的分词、批量 ONNX 推理、归一化与查询缓存 |
| ops_agent/workflow.py、ops_agent/tools.py | 查询规划、受约束的只读工具与连续超限分析 |
| resume_agent/workflow.py | 简历匹配、语义候选、人工中断和出稿 |
| news_rag/engine.py | 文档切分、并行召回、RRF、证据检查和回答 |
| news_rag/evaluate.py | 26 道开发题与 14 道补充题的标注和指标计算 |
| tests/、docs/ | 功能验证、界面截图和项目学习路线 |
