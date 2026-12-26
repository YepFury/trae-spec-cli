from __future__ import annotations

import time
from types import SimpleNamespace

from app import ai_engine as ai


def _chunk(i: int, text: str):
    return SimpleNamespace(
        id=f"c{i}",
        document_id="d1",
        content=text,
        embedding=ai.embedding_to_bytes(ai.embed_text(text)),
    )


def test_retrieval_and_generation_perf_smoke():
    chunk_text = "注意力机制通过查询与键的相似度分配权重，是 Transformer 架构的核心组件。"
    chunks = [_chunk(i, f"{chunk_text} 片段编号 {i}") for i in range(120)]
    start = time.perf_counter()
    result = ai.retrieve_chunks(chunks, "注意力机制如何计算权重")
    elapsed = time.perf_counter() - start
    assert result and elapsed < 1.0
    start = time.perf_counter()
    qs, n = ai.builtin_generate_questions([(chunk_text, "注意力机制")], {"single_choice": 3})
    build_elapsed = time.perf_counter() - start
    assert n == 3 and build_elapsed < 1.0
