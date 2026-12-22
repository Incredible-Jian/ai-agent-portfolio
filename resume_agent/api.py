import sqlite3
import threading
import uuid
from io import BytesIO
from zipfile import ZipFile

from docx import Document
from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import Field
from pypdf import PdfReader

from common import DATA, ROOT, Input, configured, check_mode
from .workflow import build_graph, PRIVATE, analyze

router = APIRouter()
saver = SqliteSaver(sqlite3.connect(DATA / "review.sqlite", check_same_thread=False))
graph = build_graph(saver)
lock = threading.Lock()


class Job(Input):
    jd: str = Field(min_length=2, max_length=6000)
    resume: str = Field(min_length=2, max_length=18000)
    cloud: bool = False


class Decision(Input):
    selected: list[int] = Field(max_length=8)
    supplement: str = Field(default="", max_length=380)


@router.get("/")
def page():
    return FileResponse(ROOT / "resume_agent/index.html")


@router.get("/config")
def config():
    return {"configured": configured()}


@router.post("/parse")
def parse(file: UploadFile):
    data = file.file.read(4_000_001)
    if len(data) > 4_000_000:
        raise HTTPException(413, "文件请控制在 4 MB 内。")
    name = (file.filename or "").lower()
    try:
        if name.endswith(".pdf"):
            pdf = PdfReader(BytesIO(data))
            if len(pdf.pages) > 12:
                raise ValueError
            text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        elif name.endswith(".docx"):
            with ZipFile(BytesIO(data)) as archive:
                if sum(i.file_size for i in archive.infolist()) > 20_000_000:
                    raise ValueError
            doc = Document(BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            parts.extend(c.text for t in doc.tables for r in t.rows for c in r.cells)
            text = "\n".join(parts)
        elif name.endswith((".md", ".txt")):
            text = data.decode("utf-8-sig")
        else:
            raise ValueError
    except Exception:
        raise HTTPException(422, "无法读取。请使用文字版 PDF（最多 12 页）、DOCX 或 UTF-8 文本。")
    if len(text.strip()) < 2:
        raise HTTPException(422, "没有提取到文字。扫描件需要先做 OCR。")
    return {"text": PRIVATE.sub("〔已隐藏〕", text.strip())}


def thread(key):
    return {"configurable": {"thread_id": str(key)}}


def snapshot(key):
    state = graph.get_state(thread(key))
    if not state.values:
        raise HTTPException(404, "该记录已清除。")
    return {"key": str(key), "pending": bool(state.next), **state.values}


@router.post("/jobs")
def start(job: Job):
    check_mode(job.cloud)
    key = uuid.uuid4()
    graph.invoke({"jd": PRIVATE.sub("〔已隐藏〕", job.jd),
                  "resume": PRIVATE.sub("〔已隐藏〕", job.resume), "cloud": job.cloud}, thread(key))
    return snapshot(key)


@router.post("/preview")
def preview(job: Job):
    return analyze(job.jd, job.resume)


@router.get("/jobs/{key}")
def read(key: uuid.UUID):
    return snapshot(key)


@router.post("/jobs/{key}/review")
def finish(key: uuid.UUID, body: Decision):
    with lock:
        job = snapshot(key)
        if not job["pending"]:
            raise HTTPException(409, "已完成确认，请勿重复提交。")
        allowed = {f["id"] for f in job["facts"]}
        if set(body.selected) - allowed or len(set(body.selected)) != len(body.selected):
            raise HTTPException(422, "请选择有效且不重复的证据。")
        if not body.selected and not body.supplement:
            raise HTTPException(422, "至少勾选一条原文或补充一项真实经历。")
        if len(body.selected) + bool(body.supplement) > 8:
            raise HTTPException(422, "每次最多确认 8 条经历。")
        graph.invoke(Command(resume=body.model_dump()), thread(key))
        return snapshot(key)


@router.delete("/jobs/{key}")
def clear(key: uuid.UUID):
    with lock:
        saver.delete_thread(str(key))
    return {"deleted": True}
