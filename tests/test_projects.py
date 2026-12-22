from io import BytesIO
import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from docx import Document
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver

from app import app
from common import DATA
from news_rag.engine import Index, Query, articles, Answer
from resume_agent.workflow import analyze, grounded, build_graph
from resume_agent.api import thread

api = TestClient(app)
JOB = {"jd": "Python、RAG、Docker 与 LangGraph", "resume":
       "使用 Python 搭建 RAG 系统。\n技能：LangGraph。计划学习 Docker。联系电话 13812345678"}


def test_matches_and_negation():
    data = analyze(**JOB)
    assert {r["skill"]: r["status"] for r in data["rows"]} == {
        "Python": "strong", "RAG": "strong", "Docker": "missing", "LangGraph": "weak"}


@pytest.mark.parametrize("claim", ["引入了 Redis", "准确率达到 99%", "独立主导项目上线", "将耗时降低了一半"])
def test_invented_claim(claim):
    assert not grounded(claim, JOB["resume"])


def test_review_recovers_and_deletes():
    first = api.post("/resume/jobs", json=JOB).json()
    key = first["key"]
    path = "/resume/jobs/" + key
    assert first["pending"] and "13812345678" not in first["resume"]
    # Fresh connection and compiled graph, as after a restart.
    with sqlite3.connect(DATA / "review.sqlite", check_same_thread=False) as conn:
        recovered = build_graph(SqliteSaver(conn)).get_state(thread(key))
        assert recovered.next == ("review",)
    assert api.post(path+"/review", json={"selected":[73]}).status_code == 422
    assert api.post(path+"/review", json={"selected":[]}).status_code == 422
    decision = {"selected":[1], "supplement":"给检索模块编写了测试"}
    final = api.post(path+"/review", json=decision).json()
    assert not final["pending"] and [i["id"] for i in final["result"]] == [1,0]
    assert "Docker" not in str(final["result"]) and "LangGraph" not in str(final["result"])
    assert api.post(path+"/review", json=decision).status_code == 409
    assert api.delete(path).is_success and api.get(path).status_code == 404


def test_document_parsers():
    doc = Document()
    doc.add_paragraph("项目经历")
    doc.add_table(1,1).cell(0,0).text = "完成了 Python 测试"
    data = BytesIO()
    doc.save(data)
    result = api.post("/resume/parse",files={"file":("cv.docx",data.getvalue())}).json()
    assert "Python" in result["text"]
    assert api.post("/resume/parse",files={"file":("bad.pdf",b"xyz")}).status_code == 422
    result = api.post("/resume/parse",files={"file":("cv.txt",b"Hello cv@example.com")}).json()
    assert "example.com" not in result["text"]


def test_local_boundaries():
    assert api.post("/resume/jobs",json=JOB,headers={"Origin":"https://example.com"}).status_code == 403
    assert api.post("/resume/jobs",json={**JOB,"cloud":True}).status_code == 409
    assert api.post("/news/ask",json={"question":"MCP","cloud":True}).status_code == 409


@pytest.fixture(scope="module")
def index():
    return Index(articles())


@pytest.mark.parametrize("strategy", ["bm25","dense","hybrid"])
def test_time_travel(index, strategy):
    r = index.run(Query(question="Claude Code 最初是在什么时候预览的？",
                        until="2025-03-01",source="Anthropic",strategy=strategy))
    assert r["hits"] and all(h["date"] <= "2025-03-01" and h["source"]=="Anthropic" for h in r["hits"])
    assert "claude4" not in {h["id"] for h in r["hits"]}


def test_no_answer(index):
    for question, until in [("明天上海天气如何？",None),("MCP 何时发布？","2000-01-01")]:
        r = index.run(Query(question=question,until=until))
        assert not r["evidence"] and r["mode"]=="证据不足"


def test_quotes_and_scores(index):
    r=index.run(Query(question="谁开源了 MCP？"))
    best=r["hits"][0]
    assert best["id"]=="mcp"
    assert best["score"]==pytest.approx(1/(20+best["dense_rank"])+1/(20+best["bm25_rank"]),abs=1e-6)
    assert all(e["body"] in r["answer"] for e in r["evidence"])


def test_article_lifecycle():
    data={"source":"本地测试","url":"https://example.org/news","title":"测试报告",
          "date":"2025-03-04","body":"本地相机项目发布了新型微距镜头和可更换的光圈组件。"*18}
    assert api.post("/news/library",json={**data,"url":"javascript:alert(1)"}).status_code==422
    article=api.post("/news/library",json=data).json()
    assert api.post("/news/library",json=data).status_code==409
    result=api.post("/news/ask",json={"question":"微距镜头","source":"本地测试"}).json()
    assert result["eligible"]>1 and len(result["hits"])==1
    assert api.delete("/news/library/"+article["id"]).is_success
    assert api.delete("/news/library/mcp").status_code==404
    assert len(api.get("/news/library").json()["docs"])==15


@pytest.fixture
def local_model(monkeypatch):
    """Exercise real LangChain/OpenAI serialization against a local, deterministic server."""
    requests, replies = [], []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            reply = replies.pop(0)
            message = ({"role":"assistant","content":None, "tool_calls":reply["tool_calls"]}
                       if "tool_calls" in reply else {"role":"assistant","content":json.dumps(reply,ensure_ascii=False)})
            payload = {"id":"chatcmpl-local","object":"chat.completion","created":1,"model":"test",
                "choices":[{"index":0,"finish_reason":"stop","message":{
                    **message}}]}
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1",0), Handler)
    worker = threading.Thread(target=server.serve_forever,daemon=True)
    worker.start()
    monkeypatch.setenv("STUDIO_BASE_URL",f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("STUDIO_MODEL","test")
    monkeypatch.setenv("STUDIO_API_KEY","local-mock")
    try:
        yield requests, replies
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def test_llm_resume(local_model):
    requests,replies=local_model
    replies.append({"items":[{"evidence_id":1,"bullet":"用 Python 搭建 RAG 系统。","question":"你怎样检查召回？"},
                             {"evidence_id":0,"bullet":"将召回率提升 50%。","question":"数据如何获得？"}]})
    job=api.post("/resume/jobs",json={**JOB,"cloud":True}).json()
    assert not requests
    path="/resume/jobs/"+job["key"]
    result=api.post(path+"/review",json={"selected":[1],"supplement":"测试了召回率"}).json()
    assert result["result"][0]["generated"] and not result["result"][1]["generated"], result
    assert "Docker" not in requests[0]["messages"][-1]["content"]
    assert "LangGraph" not in requests[0]["messages"][-1]["content"]
    assert all(set(row)=={"id","text"} for row in json.loads(requests[0]["messages"][-1]["content"]))
    api.delete(path)


def test_llm_news(local_model,index):
    requests,replies=local_model
    q=Query(question="谁开源了 MCP？",cloud=True)
    good={"summary":"Anthropic 开源了 MCP。","citations":[{"source_id":"mcp","quote":"统一的开放标准"}]}
    replies.extend([good,{"summary":"捏造的内容","citations":[{"source_id":"mcp","quote":"不存在的引用原文"}]},
                    {"summary":"模型有 9999 亿参数","citations":good["citations"]},{"x":1}])
    assert index.run(q)["mode"]=="模型综合"
    for _ in range(3):
        result=index.run(q)
        assert result["mode"]=="原文摘录" and result["warning"]
    assert len(requests)==4


def test_model_tool_call_and_recovery(local_model):
    requests, replies = local_model
    for name in ("measure_resources", "unknown_tool"):
        replies.append({"tool_calls":[{"id":"test-1","type":"function",
            "function":{"name":name,"arguments":json.dumps({"metric":"memory","host":"db-03","hours":12})}}]})
    result=api.post("/ops/ask",json={"question":"看一下数据库主机的 RAM","cloud":True}).json()
    assert result["mode"]=="模型工具调用" and result["plan"]["host"]=="db-03"
    assert requests[0]["tools"][0]["function"]["name"]=="measure_resources"
    assert "96.4" not in str(requests[0]["messages"])
    fallback=api.post("/ops/ask",json={"question":"CPU 峰值","cloud":True}).json()
    assert "切回本地" in fallback["mode"] and fallback["plan"]["metric"]=="cpu"
