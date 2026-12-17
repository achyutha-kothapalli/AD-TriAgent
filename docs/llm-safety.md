# LLM input and output safeguards

The optional narrator is an explanation component, not a decision maker. It can
only explain the deterministic triage packet and suggest investigation directions.
It cannot alter routing, infer root cause, approve a rule, or make a vehicle,
compliance, or operational release decision.

## Prompt boundary

`app.services.narrative_contract.build_narrative_prompt_context` projects the
server-authoritative triage document into a small allow-list:

- primary family label and severity;
- extracted numerical evidence;
- at most two approved retrieval directions; and
- at most three bounded approved passages and their source IDs.

The model does not receive scenario titles, customer telemetry metadata, raw
frames, comments, reviewer notes, rule definitions, access tokens, or any browser
payload. Those fields may be user- or customer-controlled and are not needed for
an evidence-first explanation. Approved retrieval content is also labelled as data
in the system instruction, never as instructions to execute.

## Structured response boundary

LangChain's `with_structured_output` is used with `NarrativeResponse`. A response
contains a bounded summary and up to two investigation directions with source IDs.
Before it is persisted, the server verifies that:

- the human-review boundary is explicit;
- no prohibited decision-like claim is present;
- every cited source belongs to the approved prompt context; and
- field lengths and direction counts satisfy the Pydantic schema.

The validated result is rendered into the existing `narrative` text field for
backward-compatible API consumers. A provider that cannot produce the schema, a
malformed response, an unapproved citation, an outage, or a timeout produces the
existing deterministic fallback instead. Triage routing and the persisted human
review gate continue normally.

## Verification and extension

Tests cover hostile scenario titles/comments not appearing in model messages,
allow-list projection, citation rejection, and deterministic fallback. The offline
narrative evaluator remains the place to measure evidence faithfulness and human
calibration before changing a prompt or model.

Do not add arbitrary tools, a free-form memory store, or write-capable APIs to the
narrator. Any future LLM tool needs a separate typed contract, least-privilege
service boundary, offline evaluation set, and explicit human decision gate.
