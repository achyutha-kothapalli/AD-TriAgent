# Retrieval-grounded investigation guidance

## Purpose and decision boundary

RAG helps a reviewer decide **what to investigate next** after deterministic
evidence extraction assigns a preliminary failure family. It does not diagnose a
root cause, determine compliance, change the route, or approve a rule.

```text
case telemetry -> deterministic evidence and route -> approved document retrieval
                                                    -> cited passages and questions
                                                    -> human expert review
```

Numerical evidence and human approval remain authoritative. An LLM may explain
only supplied evidence and retrieved material.

## Implemented corpus and chunking

`backend/app/knowledge/documents/` contains a versioned manifest and four
project-authored Markdown review guides:

- safety and trajectory conflict review;
- perception, localisation, and occlusion review;
- scenario, ODD, fallback, and handover review; and
- planning and control review.

The guides are original operational material. Their manifest preserves source
URLs, reuse basis, family tags, investigation prompts, limitations, and a corpus
version. They do not reproduce third-party PDFs, ISO standards, OEM documents, or
vehicle incident records.

`backend/app/services/retrieval.py` segments each guide into stable, overlapping
Markdown chunks. Every returned passage has a deterministic chunk ID, source
document ID, heading, checksum, and relevance score. The UI exposes the actual
retrieved passages alongside the source metadata, so a reviewer can inspect what
the RAG system used.

The dependency-free default uses lexical TF-IDF over chunks. The optional Qdrant
backend embeds **each chunk**, not one vector per document, and enforces hard
filters for approved status, corpus version, and deterministically selected
failure family.

## Ingestion policy

This repository intentionally does not scrape the web or ingest arbitrary PDFs at
runtime. Before adding a document, a data owner must establish:

1. the right to index and show the content;
2. its owner, version, source URL, and licence/reuse basis;
3. its allowed tenant/audience and retention policy; and
4. a reviewer's approval and the corpus-version change.

Add a document by placing an approved Markdown file beside `manifest.json`, adding
its metadata to the manifest, and bumping the corpus version. The next Qdrant
startup upserts version-tagged chunk vectors. A future production ingestion service
should additionally parse approved PDFs, record a durable source registry, and
remove superseded vectors under a transactional reindex job.

Do not ingest ISO standards, proprietary OEM material, customer telemetry, or
public pages with unconfirmed reuse rights without explicit approval and controls.

## Runtime behaviour

`retrieve_investigation_guidance` is an explicit LangGraph node. It persists its
result in the case, records safe observability metadata, and is visible in the
review room. A live Qdrant query failure degrades to the same approved local
TF-IDF corpus and marks the returned guidance as degraded. A Qdrant startup
failure also starts the service on the local corpus. If all retrieval fails, the
workflow records an explicit `unavailable` state with no passages or directions;
deterministic triage still runs and the case remains in human review.

`GET /api/investigation-sources` returns corpus provenance plus document and chunk
counts, including startup-degradation metadata when applicable. Retrieval needs no
LLM API key. Configure `RAG_BACKEND=qdrant` to activate the vector backend; a
blank `QDRANT_URL` uses local persisted Qdrant mode. Set
`QDRANT_TIMEOUT_SECONDS` to bound remote calls.

## Retrieval evaluation

`backend/app/knowledge/benchmarks/retrieval-v1.json` is a versioned,
project-reviewed synthetic benchmark. Each case contains a reviewer-written
investigation question, deterministic failure family, relevant-document labels,
optional stable passage labels, or an expected-abstention label. The evaluator
rejects a benchmark when its corpus ID/version differs from the active approved
corpus, so scores cannot silently mix labels with a new document set.

Run the dependency-free baseline:

```powershell
cd backend
uv run --python 3.12 python -m app.retrieval_evaluation `
  --backend tfidf `
  --top-k 3 `
  --output ../data/runtime/evaluations/retrieval-tfidf-v1.json
```

The report preserves the benchmark hash and calculates document Hit Rate@k with a
Wilson 95% interval, document Recall@k, Precision@k, mean reciprocal rank,
passage Recall@k, citation correctness, and abstention accuracy. Optional quality
gates in a benchmark manifest make a regression failure explicit; do not set a
release gate until it has been calibrated against a sufficiently large,
independently reviewed label set.

The bundled fixture is intentionally small and is not a production-performance
claim. Its out-of-scope question currently exposes that the family-filtered
baseline can return generic guidance instead of abstaining. Preserve that result
as an improvement target rather than rewriting the labels to hide it. Compare the
optional Qdrant backend with TF-IDF on this same versioned benchmark before making
backend-quality claims. Narrative unsupported-claim rates remain a separate
LLM-as-judge/human-label evaluation in `app.narrative_evaluation`.

CI uploads the bundled TF-IDF report as a regression artifact. It is not a
release quality gate: the six-case synthetic fixture is too small to establish
production performance. A retrieval outage is scored as a failure, not a
successful abstention or valid citation. For a separately reviewed benchmark
with calibrated `quality_gates`, pass `--require-quality-gate`; the command
writes its report and exits nonzero if the gate is missing or fails. Maintain
human review provenance and dataset versioning outside production telemetry.
