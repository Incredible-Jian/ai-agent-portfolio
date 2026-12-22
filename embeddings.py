"""Shared, local LangChain embeddings for both projects."""
from functools import lru_cache
import numpy as np
import onnxruntime as ort
from langchain_core.embeddings import Embeddings
from tokenizers import Tokenizer
from news_rag.fetch_model import MODEL


class BGE(Embeddings):
    def __init__(self):
        self.tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding()
        config = ort.SessionOptions()
        config.intra_op_num_threads = 3
        self.session = ort.InferenceSession(str(MODEL / "model_quantized.onnx"), config,
                                            providers=["CPUExecutionProvider"])

    def embed_documents(self, texts):
        out = []
        for i in range(0, len(texts), 12):
            enc = self.tokenizer.encode_batch(texts[i:i+12])
            inputs = {k: np.array([getattr(t, attr) for t in enc], dtype=np.int64)
                      for k, attr in (("input_ids", "ids"), ("attention_mask", "attention_mask"),
                                      ("token_type_ids", "type_ids"))}
            cls = self.session.run(None, inputs)[0][:, 0, :]
            out.extend((cls / np.linalg.norm(cls, axis=1, keepdims=True)).tolist())
        return out

    @lru_cache(maxsize=128)
    def embed_query(self, text):
        return self.embed_documents(["为这个句子生成表示以用于检索相关文章：" + text])[0]


@lru_cache(maxsize=1)
def embedding():
    return BGE()
