"""Reproducible V3 lexical-retrieval microbenchmark; not a production capacity test."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

from answerpatch.api import _rank_workspace_chunks
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base, Document, DocumentVersion, EvidenceChunk, Workspace


def run_benchmark(chunk_count: int = 1000, iterations: int = 100) -> dict:
    if chunk_count < 100 or iterations < 10:
        raise ValueError("chunk_count must be >=100 and iterations must be >=10")
    with tempfile.TemporaryDirectory(prefix="answerpatch-v3-perf-") as directory:
        engine = make_engine(f"sqlite:///{Path(directory) / 'benchmark.db'}")
        Base.metadata.create_all(engine)
        factory = make_session_factory(engine)
        with factory() as db:
            workspace = Workspace(name="V3 performance benchmark", slug="v3-performance-benchmark")
            db.add(workspace)
            db.flush()
            for index in range(chunk_count):
                document = Document(workspace_id=workspace.id, name=f"source-{index:05d}.txt")
                db.add(document)
                db.flush()
                content = (
                    f"Source {index} retention policy is 30 days. "
                    f"Backups run nightly. Security reviews occur quarterly. "
                    f"Reference marker {index:05d}."
                )
                version = DocumentVersion(
                    document_id=document.id,
                    version_number=1,
                    content_hash=hashlib.sha256(content.encode()).hexdigest(),
                    content=content,
                )
                db.add(version)
                db.flush()
                db.add(EvidenceChunk(
                    document_version_id=version.id,
                    chunk_index=0,
                    content=content,
                    content_hash=hashlib.sha256(content.encode()).hexdigest(),
                ))
            db.commit()
            workspace_id = workspace.id

        query = "What is the retention policy and how often are backups run?"
        with factory() as db:
            for _ in range(5):
                _rank_workspace_chunks(db, workspace_id, query, 10)
            samples = []
            result_count = 0
            for _ in range(iterations):
                started = time.perf_counter_ns()
                ranked = _rank_workspace_chunks(db, workspace_id, query, 10)
                samples.append((time.perf_counter_ns() - started) / 1_000_000)
                result_count = len(ranked)
        engine.dispose()

    ordered = sorted(samples)
    p95_index = min(len(ordered) - 1, max(0, int(0.95 * len(ordered)) - 1))
    return {
        "benchmark": "answerpatch-v3-lexical-retrieval-smoke",
        "scope": "SQLite single-process retrieval microbenchmark; not a production capacity or PostgreSQL throughput claim.",
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "database": "SQLite",
        },
        "workload": {
            "evidence_chunks": chunk_count,
            "warmup_queries": 5,
            "measured_queries": iterations,
            "top_k": 10,
            "query": query,
            "returned_results_per_query": result_count,
        },
        "latency_ms": {
            "mean": round(statistics.mean(samples), 3),
            "p50": round(statistics.median(samples), 3),
            "p95": round(ordered[p95_index], 3),
            "min": round(min(samples), 3),
            "max": round(max(samples), 3),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", type=int, default=1000)
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run_benchmark(args.chunks, args.iterations)
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
