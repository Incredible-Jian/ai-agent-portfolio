"""Local BGE + BM25+ retrieval, filtered before ranking and fused at chunk level."""
import json
import re
from datetime import date
from typing import Literal, TypedDict

import numpy as np
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langgraph.graph import START, END, StateGraph
from pydantic import Field, HttpUrl
from rank_bm25 import BM25Plus

from common import Input, structured
from pathlib import Path
from embeddings import embedding

ARCHIVE = Path(__file__).with_name("archive.json")
RRF_K = 20
DENSE_MIN = 0.55


class Article(Input):
    title: str = Field(min_length=2, max_length=120)
    source: str = Field(min_length=1, max_length=48)
    body: str = Field(min_length=12, max_length=12000)
    date: date
    url: HttpUrl


class Query(Input):
    question: str = Field(min_length=2, max_length=240)
    until: date | None = None
    source: str = ""
    strategy: Literal["hybrid", "bm25", "dense"] = "hybrid"
    cloud: bool = False


def articles():
    return json.loads(ARCHIVE.read_text(encoding="utf-8"))


def tokens(text):
    """Latin identifiers and overlapping Chinese bigrams, independent of a dictionary."""
    result = []
    for term in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower()):
        if term.isascii():
            result.append(term)
        else:
            result.extend(term[i:i+2] for i in range(len(term)-1))
    return result


def ranks(scores, minimum=None):
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    return {i: rank for rank, i in enumerate(order[:20], 1)
            if minimum is None or scores[i] > minimum}


class Evidence(Input):
    source_id: str
    quote: str = Field(min_length=6, max_length=350)


class Answer(Input):
    summary: str = Field(max_length=450)
    citations: list[Evidence] = Field(max_length=3)


class Search(TypedDict, total=False):
    question: str
    until: str | None
    source: str
    strategy: str
    cloud: bool
    eligible: list[int]
    sparse: list[float]
    dense: list[float]
    hits: list[dict]
    evidence: list[dict]
    answer: str
    mode: str
    warning: str


class Index:
    def __init__(self, docs):
        self.docs = docs
        self.chunks = []
        splitter = RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=46,
                separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""], keep_separator="end")
        for doc in docs:
            for j, text in enumerate(splitter.split_text(doc["body"])):
                self.chunks.append({**doc, "body": text, "chunk": j+1})
        texts = [c["title"] + " " + c["body"] for c in self.chunks]
        self.lexicon = [tokens(t) or ["_"] for t in texts]
        self.matrix = np.array(embedding().embed_documents(texts), dtype=np.float32)
        graph = StateGraph(Search)
        for node in (self.filter, self.bm25, self.semantic, self.fuse, self.extract, self.generate, self.refuse):
            graph.add_node(node.__name__, node)
        graph.add_edge(START, "filter")
        graph.add_edge("filter", "bm25")
        graph.add_edge("filter", "semantic")
        graph.add_edge(["bm25", "semantic"], "fuse")
        graph.add_conditional_edges("fuse", lambda s: "extract" if s["evidence"] else "refuse",
                                    ["extract", "refuse"])
        graph.add_conditional_edges("extract", lambda s: "generate" if s["cloud"] else END,
                                    ["generate", END])
        graph.add_edge("generate", END)
        graph.add_edge("refuse", END)
        self.graph = graph.compile()

    def filter(self, s):
        return {"eligible": [i for i, c in enumerate(self.chunks)
                             if (not s["until"] or c["date"] <= s["until"])
                             and (not s["source"] or c["source"] == s["source"])]}

    def bm25(self, s):
        if not s["eligible"]:
            return {"sparse": []}
        bm = BM25Plus([self.lexicon[i] for i in s["eligible"]], delta=0)
        return {"sparse": np.asarray(bm.get_scores(tokens(s["question"]))).tolist()}

    def semantic(self, s):
        if not s["eligible"]:
            return {"dense": []}
        vec = np.array(embedding().embed_query(s["question"]), dtype=np.float32)
        return {"dense": (self.matrix[s["eligible"]] @ vec).tolist()}

    def fuse(self, s):
        sparse, dense = ranks(s["sparse"], 0), ranks(s["dense"])
        strategy = s["strategy"]
        def score(i):
            if strategy == "bm25":
                return s["sparse"][i]
            if strategy == "dense":
                return s["dense"][i]
            return sum(1 / (RRF_K + r[i]) for r in (sparse, dense) if i in r)
        hits, seen = [], set()
        candidates = set(sparse) if strategy == "bm25" else set(dense) if strategy == "dense" else set(sparse) | set(dense)
        for i in sorted(candidates, key=lambda i: (-score(i), i)):
            c = self.chunks[s["eligible"][i]]
            if c["id"] in seen:
                continue
            seen.add(c["id"])
            hits.append({**c, "bm25_rank": sparse.get(i), "dense_rank": dense.get(i),
                         "bm25": round(s["sparse"][i], 3), "similarity": round(s["dense"][i], 4),
                         "score": round(score(i), 6)})
            if len(hits) >= 5:
                break
        # Keep retrieval metrics independent from the answer gate.
        best = max((h["similarity"] for h in hits), default=0)
        lexical_best = max((h["bm25"] for h in hits), default=0)
        compare = re.search(r"对比|区别|差别|分别|异同|经历|哪些发布|和.+谁", s["question"])
        evidence = []
        for h in hits:
            subject = re.sub(r"(是吗|是多少|有多少|是什么|有哪些|为什么|什么时候|怎么|如何|哪个|谁的)", " ", s["question"])
            overlap = set(tokens(subject)) & set(tokens(h["title"] + h["body"]))
            topical = any(not t.isascii() for t in overlap)
            lexical = (topical and h["bm25"] >= max(3, lexical_best * (.28 if compare else .6))
                       and h["similarity"] >= .40)
            semantic = h["similarity"] >= max(DENSE_MIN, best - .045)
            if lexical or semantic:
                evidence.append(h)
        evidence = evidence[:3 if compare else 2]
        return {"hits": hits, "evidence": evidence}

    def refuse(self, s):
        return {"mode": "证据不足", "answer": "当前范围内没有资料。" if not s["eligible"] else
                "没有找到足够相关的证据。请换个关键词、调整日期或补充资料。"}

    def extract(self, s):
        return {"answer": "\n".join(f'[{i}] {h["body"]}' for i, h in enumerate(s["evidence"], 1)),
                "mode": "原文摘录", "warning": ""}

    def generate(self, s):
        try:
            sources = {h["id"]: h for h in s["evidence"]}
            response = structured(Answer, "仅凭资料用中文回答，不添加推断。每条引用的 source_id 是资料 id，"
                "quote 必须是正文 body 中一段连续原文。summary 不写引用编号。无法回答请返回空 summary 和空列表。",
                {"question": s["question"], "articles": [{k:h[k] for k in ("id","date","title","body")}
                                                          for h in sources.values()]})
            if not response.summary and not response.citations:
                return {**self.refuse(s), "evidence": []}
            if not response.summary or not response.citations:
                raise ValueError
            verified = []
            for c in response.citations:
                hit = sources[c.source_id]
                if c.quote not in hit["body"]:
                    raise ValueError
                verified.append({**hit, "quote": c.quote})
            basis = " ".join(h["quote"] + " " + h["date"] + " " + h["title"] for h in verified)
            if set(re.findall(r"\d+(?:\.\d+)?%?", response.summary)) - set(re.findall(r"\d+(?:\.\d+)?%?", basis)):
                raise ValueError
            return {"answer": response.summary, "evidence": verified, "mode": "模型综合"}
        except Exception:
            return {"warning": "请求失败或引用未通过核对，已回退到资料摘录。"}

    def run(self, query):
        state = self.graph.invoke(query.model_dump(mode="json"))
        return {k: state.get(k, "") for k in ("answer", "mode", "warning", "hits", "evidence")} | {
            "eligible": len(state["eligible"]), "strategy": query.strategy}
