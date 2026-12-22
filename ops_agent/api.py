from fastapi import APIRouter
from fastapi.responses import FileResponse
from common import ROOT, configured, check_mode
from .workflow import Question, workflow

router = APIRouter()


@router.get("/")
def page():
    return FileResponse(ROOT / "ops_agent/index.html")


@router.get("/config")
def config():
    return {"configured": configured()}


@router.post("/ask")
def ask(query: Question):
    check_mode(query.cloud)
    state = workflow.invoke(query.model_dump())
    if state.get("error"):
        return {"error":state["error"], "trace":["请求未执行"]}
    return {k: state[k] for k in ("plan","mode","trace","answer","audit","data")} | {
        "windows":state.get("windows",[])}
