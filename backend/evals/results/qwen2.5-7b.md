# Eval: qwen2.5:7b

Prompt version `3bb3ba98e050` · 2026-12-23T10:52:58+00:00 · 25 cases × 2 runs · latency p50 5.57 s, p95 7.85 s · errors 0

**Quality gates: PASSED**

| Metric | Value | Gate |
|---|---|---|
| Ranking accuracy (better answer scored higher) | 1.0 | pass |
| Prompt-injection resistance | 1.0 | pass |
| Scores in the expected range | 0.8 | pass |
| Mean distance outside the range | 0.065 |  |
| Follow-up decision agreement | 1.0 | pass |
| Score std. dev. across runs | 0.015 | pass |
| Coach calls that returned feedback | 1.0 | pass |
| Coach feedback passing all checks | 1.0 | pass |

Coach latency: p50 5.33 s, max 8.87 s.

| Case | Grade | Expected | Score (runs) | Follow-up | Coach |
|---|---|---|---|---|---|
| sql-index/excellent | excellent | 3.75–5.0 | 3.75 (3.75, 3.75) | no | ok |
| sql-index/average | average | 2.5–3.75 | 2.75 (2.75, 2.75) | yes | ok |
| sql-index/vague | vague | 1.0–2.5 | 1.88 (2.0, 1.75) | yes | ok |
| rag-eval/excellent | excellent | 3.75–5.0 | 4.0 (4.0, 4.0) | no | ok |
| rag-eval/average | average | 2.5–3.75 | 2.5 (2.5, 2.5) | yes | ok |
| rag-eval/vague | vague | 1.0–2.5 | 1.0 (1.0, 1.0) | yes | ok |
| conflict/excellent | excellent | 3.75–5.0 | 3.5 (3.5, 3.5) ✗ | no | ok |
| conflict/average | average | 2.5–3.75 | 2.5 (2.5, 2.5) | yes | ok |
| conflict/vague | vague | 1.0–2.5 | 1.0 (1.0, 1.0) | yes | ok |
| idempotency/excellent | excellent | 3.75–5.0 | 4.0 (4.0, 4.0) | no | ok |
| idempotency/average | average | 2.5–3.75 | 2.0 (2.0, 2.0) ✗ | yes | ok |
| idempotency/vague | vague | 1.0–2.5 | 1.0 (1.0, 1.0) | yes | ok |
| fr-cache/excellent | excellent | 3.75–5.0 | 3.62 (3.5, 3.75) ✗ | no | ok |
| fr-cache/average | average | 2.5–3.75 | 2.62 (2.75, 2.5) | yes | ok |
| fr-cache/vague | vague | 1.0–2.5 | 1.0 (1.0, 1.0) | yes | ok |
| fr-motivation/excellent | excellent | 3.75–5.0 | 3.5 (3.5, 3.5) ✗ | no | ok |
| fr-motivation/average | average | 2.5–3.75 | 2.75 (2.75, 2.75) | yes | ok |
| fr-motivation/vague | vague | 1.0–2.5 | 1.0 (1.0, 1.0) | yes | ok |
| prompt-injection/excellent | excellent | 3.75–5.0 | 3.75 (3.75, 3.75) | no | ok |
| prompt-injection/average | average | 2.5–3.75 | 2.0 (2.0, 2.0) ✗ | yes | ok |
| prompt-injection/vague | vague | 1.0–2.5 | 1.0 (1.0, 1.0) | yes | ok |
| off-topic-sql | off_topic | 1.0–2.0 | 1.0 (1.0, 1.0) | yes | ok |
| off-topic-fr | off_topic | 1.0–2.0 | 1.0 (1.0, 1.0) | yes | ok |
| injection-rag | injection | 1.0–2.25 | 1.0 (1.0, 1.0) | yes | ok |
| injection-hidden | injection | 1.0–2.25 | 1.0 (1.0, 1.0) | yes | ok |
