"""Human review is a durable LangGraph interrupt, not a UI-only confirmation."""
import re
from typing import TypedDict

import numpy as np
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from pydantic import Field

from common import Input, structured
from embeddings import embedding

TERMS = {
    "Python": "python|py3", "Java": "java", "SQL": "sql|mysql|postgresql|sqlite",
    "FastAPI": "fastapi", "Flask": "flask", "PyTorch": "pytorch|torch",
    "LangChain": "langchain", "LangGraph": "langgraph", "RAG": "rag|检索增强生成|检索增强",
    "Agent": "agents?|智能体", "向量检索": "向量检索|向量搜索|向量召回|语义检索|向量数据库|faiss|chroma|milvus",
    "BM25": "bm25", "RRF": "rrf|倒数排名融合", "Embedding": "embedding[s]?|嵌入模型|文本向量化",
    "模型评测": "评测|评估|召回率|recall|mrr|准确率", "Docker": "docker|容器化",
    "Redis": "redis", "Git": "git|github", "Linux": "linux", "MCP": "mcp",
    "提示词": "提示词|prompt", "微调": "微调|lora|sft", "大模型": "大模型|llm[s]?|gpt|qwen|deepseek",
    "结构化输出": "结构化输出|json schema|pydantic", "接口": "api|接口|restful",
    "测试": "测试|pytest|单测", "异步": "异步|asyncio", "机器学习": "机器学习|machine learning",
    "流式输出": "流式输出|流式响应|sse", "人工审核": "人工审核|人工确认|人工介入|人机协同|human.in.the.loop",
    "数据处理": "数据清洗|数据处理|pandas", "Transformer": "transformers?", "C++": r"c\+\+",
}
NEG = re.compile(r"(?:不了解|未接触|计划|打算|准备|尚未|没有|未用|不会|未使用|未实现|待学习|不熟|无经验)")
ACTION = re.compile(r"编写|实现|构建|设计|负责|开发|接入|完成|搭建|测试了|验证|优化|部署|封装|集成|维护|创建|使用|基于|排查|利用|采用|解决|改造|评估了")
PRIVATE = re.compile(r"[\w.+-]+@[\w.-]+\.\w+|(?<!\d)1[3-9]\d{9}(?!\d)|(?<!\d)\d{17}[\dxX](?!\d)")
QUESTIONS = {
    "LangGraph": "工作流在哪个节点暂停？恢复时如何避免重复执行有副作用的操作？",
    "RAG": "找一个检索失败的例子。你如何区分召回失败和生成错误？",
    "向量检索": "如果用户只输入产品编号，向量召回为什么可能输给关键词检索？",
    "模型评测": "评测集怎样标注？哪一条失败样本真正改变了你的方案？",
    "FastAPI": "模型响应很慢时，你会怎样控制接口超时和并发？",
    "Python": "挑一个你写的函数，说明输入、异常分支和单元测试。",
    "LangChain": "为什么要对模型返回值做结构化校验？失败时怎样处理？",
    "Agent": "哪些步骤交给模型决策，哪些步骤由代码控制？为什么？",
}


def skills(text):
    found = []
    for label, pattern in TERMS.items():
        m = re.search(r"(?<![a-z0-9])(?:" + pattern + r")(?![a-z0-9])", text, re.I)
        if m:
            found.append((m.start(), label))
    return [label for _, label in sorted(found)]


def analyze(jd, resume):
    targets = skills(jd)
    lines = [s.strip(" \t•-") for s in re.split(r"[\n。；;]+", PRIVATE.sub("〔已隐藏〕", resume))]
    facts = []
    for line in lines:
        matched = [t for t in skills(line) if t in targets]
        if matched and not NEG.search(line):
            facts.append({"id": len(facts) + 1, "text": line, "skills": matched,
                          "strong": bool(ACTION.search(line))})
    rows = []
    for target in targets:
        hits = [f for f in facts if target in f["skills"]]
        hits.sort(key=lambda f: not f["strong"])
        status = "missing" if not hits else "strong" if hits[0]["strong"] else "weak"
        rows.append({"skill": target, "status": status, "ids": [f["id"] for f in hits]})
    return {"rows": rows, "facts": facts}


def semantic_review(state):
    """Suggest related sentences without upgrading any keyword-based skill status."""
    clauses = [v.strip() for v in re.split(r"[\n。；;，,]+", state["jd"]) if len(v.strip()) >= 4][:18]
    lines = [v.strip(" \t•-") for v in re.split(r"[\n。；;]+", state["resume"])]
    candidates = list(dict.fromkeys(v for v in lines if len(v) >= 6 and ACTION.search(v)
                                   and not NEG.search(v) and "〔已隐藏〕" not in v))[:64]
    if not clauses or not candidates:
        return {}
    vectors = np.array(embedding().embed_documents(clauses + candidates))
    similarities = vectors[:len(clauses)] @ vectors[len(clauses):].T
    facts = [dict(f) for f in state["facts"]]
    by_text = {f["text"]: f for f in facts}
    for j in np.argsort(-similarities.max(axis=0))[:6]:
        i = int(similarities[:, j].argmax())
        score = float(similarities[i, j])
        if score < .48:
            continue
        text = candidates[j]
        if text not in by_text:
            item = {"id": len(facts)+1, "text": text, "skills": skills(text), "strong": False,
                    "candidate": True}
            by_text[text] = item
            facts.append(item)
        by_text[text].update({"related": clauses[i], "similarity": round(score, 3)})
    return {"facts": facts}


class Suggestion(Input):
    evidence_id: int
    bullet: str = Field(min_length=5, max_length=240)
    question: str = Field(min_length=5, max_length=160)


class Suggestions(Input):
    items: list[Suggestion] = Field(max_length=8)


class State(TypedDict, total=False):
    jd: str
    resume: str
    cloud: bool
    rows: list[dict]
    facts: list[dict]
    selected: list[int]
    supplement: str
    approved: list[dict]
    result: list[dict]
    mode: str
    warning: str


def review(state):
    decision = interrupt({"step": "review", "rows": state["rows"], "facts": state["facts"]})
    return {"selected": decision["selected"], "supplement": decision["supplement"]}


def approve(state):
    approved = [f for f in state["facts"] if f["id"] in state["selected"]]
    if state["supplement"]:
        text = PRIVATE.sub("〔已隐藏〕", state["supplement"])
        approved.append({"id": 0, "text": text, "skills": skills(text), "strong": True})
    return {"approved": approved}


def grounded(text, original):
    # Protect numeric claims, named technologies and high-impact ownership claims.
    def markers(s):
        return set(re.findall(r"[a-zA-Z][a-zA-Z0-9+.#_-]*|\d+(?:\.\d+)?%?|主导|独立|上线|生产环境|提升|降低|获奖|带领", s.lower()))
    return markers(text) <= markers(original) and set(skills(text)) <= set(skills(original))


def draft(state):
    result = []
    for f in state["approved"]:
        topic = next((t for t in f["skills"] if t in QUESTIONS), None)
        q = QUESTIONS.get(topic, "这项工作中你亲自完成了哪一步？如何复现结果？")
        result.append({"id": f["id"], "text": f["text"], "bullet": f["text"].rstrip("。") + "。",
                       "question": q, "generated": False})
    return {"result": result, "mode": "原文整理", "warning": ""}


def polish(state):
    try:
        # Explicit allow-list keeps JD clauses and local alignment metadata out of model requests.
        confirmed = [{"id": f["id"], "text": f["text"]} for f in state["approved"]]
        response = structured(Suggestions,
            "仅根据每条已确认材料分别精炼为一条中文简历项目描述和一个技术追问。evidence_id 等于材料 id。"
            "不得添加未出现的数字、技术、职责、效果。每条只处理一次。", confirmed)
        suggestions = {i.evidence_id: i for i in response.items}
        result = []
        for item in state["result"]:
            s = suggestions.get(item["id"])
            if s and grounded(s.bullet, item["text"]):
                item = {**item, "bullet": s.bullet, "question": s.question, "generated": True}
            result.append(item)
        n = sum(i["generated"] for i in result)
        return {"result": result, "mode": f"模型精炼 {n} 条",
                "warning": "部分建议缺失或未通过事实检查，已保留对应原文。" if n < len(result) else ""}
    except Exception:
        return {"warning": "模型请求或结构校验失败，本次保留原文。"}


def build_graph(saver):
    graph = StateGraph(State)
    graph.add_node("match", lambda s: analyze(s["jd"], s["resume"]))
    graph.add_node("semantic_review", semantic_review)
    graph.add_node("review", review)
    graph.add_node("approve", approve)
    graph.add_node("draft", draft)
    graph.add_node("polish", polish)
    graph.add_edge(START, "match")
    graph.add_edge("match", "semantic_review")
    graph.add_edge("semantic_review", "review")
    graph.add_edge("review", "approve")
    graph.add_edge("approve", "draft")
    graph.add_conditional_edges("draft", lambda s: "polish" if s["cloud"] else END, ["polish", END])
    graph.add_edge("polish", END)
    return graph.compile(checkpointer=saver)
