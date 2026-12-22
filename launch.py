"""Windows-friendly bootstrap and local launcher. No global package changes."""
import os
import subprocess
import sys
from pathlib import Path
import threading
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8765"


def ready():
    try:
        with urllib.request.urlopen(URL + "/resume/config", timeout=1) as r:
            return r.status == 200 and b'"configured"' in r.read(128)
    except OSError:
        return False


def open_when_ready():
    for _ in range(60):
        if ready():
            webbrowser.open(URL + "/ops/")
            return
        time.sleep(.5)


def main():
    os.chdir(ROOT)
    if ready():
        webbrowser.open(URL + "/ops/")
        return
    if sys.prefix == sys.base_prefix:
        raise SystemExit("请使用 start.cmd 或项目虚拟环境运行。")
    try:
        import uvicorn
        import fastapi, langgraph.checkpoint.sqlite, langchain_openai, tokenizers, onnxruntime
        import docx, pypdf, rank_bm25, langchain_text_splitters, multipart
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        import uvicorn
    from news_rag.fetch_model import fetch
    fetch()
    threading.Thread(target=open_when_ready, daemon=True).start()
    print("Ops " + URL + "/ops/\nResume  " + URL + "/resume/\nNews    " + URL + "/news/\nPress Ctrl+C to stop.")
    uvicorn.run("app:app", host="127.0.0.1", port=8765, access_log=False)


if __name__ == "__main__":
    main()
