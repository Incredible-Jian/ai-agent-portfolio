import hashlib
import json
from threading import RLock

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from common import DATA, ROOT, check_mode, configured
from .engine import Article, Index, Query, articles

router = APIRouter()
lock = RLock()
custom = DATA / "articles.json"
index = None


def extras():
    return json.loads(custom.read_text("utf-8")) if custom.exists() else []


def replace(docs):
    global index
    updated = Index(articles() + docs)
    temp = custom.with_suffix(".tmp")
    temp.write_text(json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(custom)
    index = updated


def current():
    global index
    with lock:
        if index is None:
            index = Index(articles() + extras())
        return index


@router.get("/")
def page():
    return FileResponse(ROOT / "news_rag/index.html")


@router.get("/library")
def library():
    docs = articles() + extras()
    return {"docs": sorted(docs, key=lambda d: d["date"], reverse=True), "configured": configured()}


@router.get("/evaluation")
def evaluation():
    return FileResponse(ROOT / "news_rag/evaluation.json")


@router.post("/library")
def add(doc: Article):
    item = doc.model_dump(mode="json")
    with lock:
        docs = extras()
        if len(docs) >= 50:
            raise HTTPException(422, "演示库最多新增 50 篇，请先删除旧文。")
        if any(d["url"].rstrip("/") == item["url"].rstrip("/") or d["body"] == item["body"]
               for d in articles() + docs):
            raise HTTPException(409, "已收录相同网址或正文。")
        item["id"] = "user-" + hashlib.sha256(doc.body.encode()).hexdigest()[:16]
        replace(docs + [item])
    return item


@router.delete("/library/{key}")
def remove(key: str):
    with lock:
        docs = extras()
        keep = [d for d in docs if d["id"] != key]
        if len(keep) == len(docs):
            raise HTTPException(404, "仅可移除自己添加的文章。")
        replace(keep)
    return {"deleted": True}


@router.post("/ask")
def ask(query: Query):
    check_mode(query.cloud)
    return current().run(query)
