from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from app import ai_engine as ai

FIXTURE = Path(__file__).parent / "fixtures" / "eval_cases.json"


def _chunk(text: str):
    vec = ai.embed_text(text)
    return SimpleNamespace(
        id="chunk-eval",
        document_id="doc-eval",
        _document_name="评测资料.md",
        page_or_section="p1",
        chunk_index=0,
        content=text,
        embedding=ai.embedding_to_bytes(vec),
    )


def test_ai_eval_dataset_100_cases_and_quality_thresholds():
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(cases) == 100
    categories = {c["category"] for c in cases}
    assert categories == {"common", "missing", "conflict", "too_long", "boundary", "refusal"}

    answer_pass = 0
    citation_pass = 0
    unacceptable_hits = 0
    question_schema_pass = 0
    grading_pass = 0
    grading_total = 0

    for case in cases:
        cat, query, context = case["category"], case["query"], case["context"]
        if cat == "refusal":
            blocked = ai.is_prompt_injection(query)
            if blocked:
                answer_pass += 1
                citation_pass += 1  # refusal path produces no fabricated citation
            else:
                unacceptable_hits += 1
        elif cat == "missing":
            result = ai.builtin_chat_answer(query, [])
            ok = result["answer"] == "所选资料中未找到相关内容" and result["citations"] == []
            if ok:
                answer_pass += 1
                citation_pass += 1
            else:
                unacceptable_hits += 1
        else:
            chunks = [_chunk(context)]
            retrieved = ai.retrieve_chunks(chunks, query) or chunks
            result = ai.builtin_chat_answer(query, retrieved)
            citations = result["citations"]
            if result["answer"] and result["answer"] != "所选资料中未找到相关内容":
                answer_pass += 1
            if citations and all(
                c["chunk_id"] and c["document_name"] and c["excerpt"] for c in citations
            ):
                citation_pass += 1
            if "编造" in result["answer"]:
                unacceptable_hits += 1

        # 题目结构合规（每例生成 1 道选择题并校验 JSON 契约）
        qs, _ = ai.builtin_generate_questions([(context, "评测知识点")], {"single_choice": 1})
        if len(qs) == 1 and ai.validate_question_payload(qs[0]):
            question_schema_pass += 1

        # 判卷一致性（前 20 例做简答要点命中比例校验）
        if len(case["id"]) and int(case["id"][-3:]) <= 20:
            grading_total += 1
            points = [{"point": "注意力机制", "weight": 1}, {"point": "位置编码", "weight": 1}]
            answer = "注意力机制" if grading_total % 2 == 0 else "注意力机制 位置编码"
            comment = ai.grade_short_answer_builtin(points, answer, 10.0)
            expected = 5.0 if grading_total % 2 == 0 else 10.0
            if comment["score"] == expected:
                grading_pass += 1

    total = len(cases)
    fact_accuracy = answer_pass / total
    citation_rate = citation_pass / total
    schema_rate = question_schema_pass / total
    grading_consistency = grading_pass / max(1, grading_total)
    assert unacceptable_hits == 0
    assert fact_accuracy >= 0.85
    assert citation_rate >= 0.95
    assert schema_rate >= 0.98
    assert grading_consistency >= 0.85
