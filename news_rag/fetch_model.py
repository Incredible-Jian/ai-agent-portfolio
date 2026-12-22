"""Fetch pinned BGE artifacts and validate them before replacing local files."""
import hashlib
from pathlib import Path
import urllib.request

MODEL = Path(__file__).parent / "model"
REVISION = "75c43b069aac4d136ba6bc1122f995fedcfd2781"
FILES = {
    "tokenizer.json": "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
    "onnx/model_quantized.onnx": "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc",
}


def fetch():
    MODEL.mkdir(exist_ok=True)
    for name, digest in FILES.items():
        target = MODEL / Path(name).name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
            continue
        for mirror in ("huggingface.co", "hf-mirror.com"):
            try:
                url = f"https://{mirror}/Xenova/bge-small-zh-v1.5/resolve/{REVISION}/{name}"
                with urllib.request.urlopen(url, timeout=90) as response:
                    content = response.read()
                if hashlib.sha256(content).hexdigest() != digest:
                    raise ValueError("文件校验失败")
                target.write_bytes(content)
                break
            except (OSError, ValueError) as exc:
                print(mirror, exc)
        else:
            raise RuntimeError(f"无法下载 {name}，请检查网络后重试。")


if __name__ == "__main__":
    fetch()
