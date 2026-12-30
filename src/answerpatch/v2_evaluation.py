"""Controlled V2 comparison of dependency-selective checks with full regeneration."""
from __future__ import annotations
import json
import tempfile
from pathlib import Path
from .engine import AnswerPatch
from .v2 import AnswerPatchV2


def run_v2_benchmark() -> dict:
    with tempfile.TemporaryDirectory(prefix="answerpatch-v2-eval-") as directory:
        db_path = Path(directory) / "benchmark.db"
        base = AnswerPatch(db_path)
        v2 = AnswerPatchV2(db_path)
        base.add_source("policy", "Support is open Monday to Friday. Replies take two days. The office is in Chennai.")
        answer_id = base.create_answer(
            "What are the support details?",
            "Support is open Monday to Friday. Replies take two days. The office is in Chennai.",
            "policy",
        )
        v2.register_answer_claims(answer_id)
        import sqlite3
        with sqlite3.connect(db_path) as db:
            chunk_ids = [row[0] for row in db.execute("SELECT id FROM evidence_chunks ORDER BY id")]
        for ordinal, chunk_id in enumerate(chunk_ids):
            v2.add_evidence_group(answer_id, ordinal, "ALTERNATIVE", [{"evidence_chunk_id": chunk_id}])
        base.revise_source("policy", "Support is open Tuesday to Friday. Replies take two days. The office is in Chennai.")
        result = v2.revalidate_answer(answer_id)
        return {
            "benchmark": "answerpatch-v2-controlled-dependency-comparison",
            "method": "NLI when configured; otherwise explicitly labelled lexical baseline",
            "note": "A deterministic, hand-authored workflow benchmark; not a general accuracy claim.",
            "selective_revalidation": result,
            "full_regeneration": {"claims_revalidated": result["full_regeneration_claims"]},
            "efficiency": {
                "selective_claim_checks": result["revalidated_claims"],
                "full_regeneration_claim_checks": result["full_regeneration_claims"],
                "checks_avoided": result["avoided_revalidations"],
            },
            "audit_chain": v2.verify_audit(),
        }


def write_v2_report(path: str | Path) -> dict:
    result = run_v2_benchmark()
    Path(path).write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
