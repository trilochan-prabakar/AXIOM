# V3 performance smoke benchmark

CI runs `scripts/benchmark_v3.py` against a reproducible SQLite fixture containing 1,000 evidence chunks. It performs five warm-up retrievals and measures 100 identical top-10 lexical retrieval queries. The JSON artifact records Python/platform metadata, workload dimensions, result count, and mean/p50/p95/min/max latency.

This is a regression-observation microbenchmark, not a production capacity test, PostgreSQL throughput claim, multi-user load test, or service-level objective. Results vary with the runner and should be compared only across similar environments. Production sizing still requires a deployment-specific PostgreSQL and concurrent API workload test.
