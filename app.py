"""Local entry point for the three applications."""
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from common import ROOT
from resume_agent.api import router as resume
from news_rag.api import router as news
from ops_agent.api import router as ops

app = FastAPI(title="Agent Studio", version="1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.method not in {"GET", "HEAD"}:
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "只接受本站提交"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/ops/")


app.include_router(resume, prefix="/resume", tags=["简历助手"])
app.include_router(news, prefix="/news", tags=["新闻问答"])
app.include_router(ops, prefix="/ops", tags=["云资源问数"])
app.mount("/web", StaticFiles(directory=ROOT / "web"), name="web")
