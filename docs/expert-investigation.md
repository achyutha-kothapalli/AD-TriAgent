# Expert investigation subgraph

## Purpose

`app.workflows.expert_investigation.ExpertInvestigationGraph` is the bounded
supervisor/sub-agent portion of the triage workflow. It prepares a compact,
shared-context brief for the human specialist who will investigate a disengagement.
It does not replace that specialist, the system owner, or deterministic routing.

## Flow

```text
deterministic triage + approved retrieval guidance
                     |
               supervisor node
                     |
      primary family + contributing family assignments
                     |
 safety | perception | prediction | planning | ODD/handover specialist nodes
                     |
           schema-validated advisory briefs
                     |
            existing human review route
```

The supervisor selects the primary failure family and at most the two
deterministically computed contributing families. It dispatches only to the five
fixed specialist nodes. The current implementation executes these bounded nodes
sequentially; it does not claim parallel execution or autonomous collaboration.

## Shared context and guardrails

Every selected specialist receives the same server-authoritative triage context:

- deterministic evidence items;
- the already-selected primary family and contributing factors; and
- approved retrieval-source identifiers, when retrieval is available.

Each output conforms to `ExpertInvestigationBrief` in `app.models`: a role,
selection basis, objective, evidence focus, investigation questions, source IDs,
and an explicit decision boundary. Static question templates prevent the graph
from inventing observations or turning a review task into a root-cause claim.

The parent workflow owns `primary_family`, `review_route`, and
`awaiting_human_review`. If the subgraph is unavailable, it records a redacted
observer status and persists an empty brief list; deterministic routing and human
review continue. Neither this graph nor the optional LLM narrator can activate a
rule or approve a safety decision.

## Extension path

An LLM can be introduced inside a specialist node only after adding a strict
structured-output contract, approved-context boundary, evaluation set, and
human-label calibration. It must remain an advisory brief generator and must not
gain write access to triage routing, rule activation, or review decisions.
