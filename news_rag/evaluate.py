"""A deliberately small, auditable regression set. No external LLM or judge."""
import json
from pathlib import Path

from .engine import Index, Query, articles, DENSE_MIN, RRF_K

# Relevant IDs are document-level labels. Empty means the corpus lacks an answer.
CASES = [
    ("哪款模型把语音、画面和文本统一起来？", ["4o"], None),
    ("怎样约束模型返回字段的类型？", ["schema"], None),
    ("o1-preview 的设计思路是什么？", ["o1"], None),
    ("Claude 怎么在屏幕上点击和打字？", ["computer"], None),
    ("ChatGPT 搜索如何给出信息来源？", ["search"], None),
    ("哪个协议让助手统一对接多个数据源？", ["mcp"], None),
    ("哪个 MoE 模型总参数量为 671B？", ["v3"], None),
    ("DeepSeek-R1 开放了多少个蒸馏模型？", ["r1"], None),
    ("哪项功能可以帮我查很多网站并写调研报告？", ["research"], None),
    ("Claude Code 最初是在什么时候预览的？", ["sonnet"], "2025-03-01"),
    ("OpenAI 为开发 Agent 提供了哪些内置工具？", ["agents"], None),
    ("V3-0324 在前端开发上有哪些变化？", ["0324"], None),
    ("哪个云端编程助手可以同时修几个 bug？", ["codex"], None),
    ("Claude Code 何时结束研究预览正式可用？", ["claude4"], None),
    ("gpt-oss 开放权重有哪些尺寸？", ["oss"], None),
    ("Claude Code 从预览到正式可用经历了哪些发布？", ["sonnet","claude4"], None),
    ("OpenAI 和 Anthropic 谁推出了电脑操作能力？", ["computer","agents"], None),
    ("OpenAI 的联网搜索和深度研究有什么差别？", ["search","research"], None),
    ("如何保证生成的 JSON 结构符合预期？", ["schema"], None),
    ("MCP 是谁开源的？", ["mcp"], None),
    ("上海明天会下雨吗？", [], None),
    ("世界杯决赛比分是多少？", [], None),
    ("如何用空气炸锅做蛋糕？", [], None),
    ("长江大桥每天车流量是多少？", [], None),
    ("R1 的蒸馏模型什么时候发布？", [], "2024-01-01"),
    ("GPT-4o 的训练电费是多少？", [], None),
]


CHALLENGE = [
    ("哪项标准能减少逐个系统写连接器的麻烦？", ["mcp"], None),
    ("如何让返回对象严格遵守我指定的数据类型？", ["schema"], None),
    ("哪两次发布分别涉及会用鼠标的模型和开发者可用的电脑工具？", ["computer","agents"], None),
    ("哪次更新让我能直接在命令行让 AI 帮我写代码？", ["sonnet"], "2025-04-01"),
    ("什么产品可以交付有引用的跨站研究成果？", ["research"], None),
    ("哪两款推理模型可以自行下载并按硬件选大小？", ["oss"], None),
    ("哪些公告说明了采用 MIT 授权的模型？", ["r1","0324"], None),
    ("想让多个代码修复任务在隔离环境里同时跑，可以用什么？", ["codex"], None),
    ("哪个模型能兼顾听、看和即时对话？", ["4o"], None),
    ("2024 年底之前推出的专家混合模型有多少参数？", ["v3"], "2024-12-31"),
    ("Claude Code 每月订阅价格是多少？", [], None),
    ("MCP 使用的默认网络端口是多少？", [], None),
    ("深圳地铁七号线怎么换乘？", [], None),
    ("DeepSeek-R1 的训练用了多少张显卡？", [], None),
]


def measure(index, cases):
    report = {"documents": len(index.docs), "gate": DENSE_MIN, "rrf_k": RRF_K, "methods": {}}
    for method in ("bm25", "dense", "hybrid"):
        rows = []
        for q, expected, until in cases:
            r = index.run(Query(question=q, strategy=method, until=until))
            ids = [h["id"] for h in r["hits"]][:3]
            rr = next((1 / i for i, k in enumerate(ids, 1) if k in expected), 0)
            rows.append({"q": q, "until": until, "expected": expected, "top3": ids, "rr": rr,
                         "recall": len(set(expected) & set(ids)) / len(expected) if expected else None,
                         "abstained": not r["evidence"],
                         "max_cosine": max((h["similarity"] for h in r["hits"]), default=0)})
        positive = [x for x in rows if x["expected"]]
        negative = [x for x in rows if not x["expected"]]
        metrics = {"recall@3": sum(x["recall"] for x in positive)/len(positive),
                   "mrr@3": sum(x["rr"] for x in positive)/len(positive),
                   "hit@1": sum(x["rr"] == 1 for x in positive)/len(positive),
                   "answered_positive": sum(not x["abstained"] for x in positive),
                   "refused_negative": sum(x["abstained"] for x in negative)}
        print(method, metrics)
        report["methods"][method] = {"metrics": metrics, "cases": rows}
    return report


def evaluate():
    index = Index(articles())
    report = measure(index, CASES)
    report["challenge"] = measure(index, CHALLENGE)
    Path(__file__).with_name("evaluation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    evaluate()
