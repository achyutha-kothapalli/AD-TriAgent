# Customer telemetry data contract

AD-TriAgent accepts a canonical scenario document with an event identifier, title,
event-frame index, 10 Hz replay frames, ego and surrounding-actor state, numerical
metrics, alerts, and optional known labels. The internal models are defined in
`backend/app/models.py`.

The adapter profiles map a customer's nested event packet to this contract. Required
inputs are: a safe incident ID, a frame list, finite ego `x/y` position and speed,
strictly increasing timestamps, and every metric used by deterministic triage. The
profile itself is versioned and validated before mapping.

Mapping emits a data-quality report alongside the canonical scenario. It reports
the available pre/post-event duration, missing or invalid metric samples, timestamp
order, and one explicit `triage_eligible` flag. The default requirement is the
product's **-10 s to +5 s** review window. Missing metrics are never silently
treated as safe zeroes: the canonical replay retains a neutral placeholder only so
an operator can inspect the packet, while the quality report makes it ineligible
for triage.

Try the included mapping:

```powershell
cd backend
uv run python -m app.integrations.telemetry_adapter `
  --profile ../customer_profiles/urban-delivery-fleet.json `
  --input ../samples/customer_telemetry/urban-delivery-event.json `
  --output ../data/generated/scenario-urban-0001.json `
  --quality-output ../data/runtime/urban-0001-quality.json
```

Add `--require-triage-eligible` to fail the command before it writes a scenario
that does not satisfy the data-quality gate. The included two-frame example is
deliberately useful for mapping review but is not eligible for a production-style
triage window.

The profiles are examples, not real OEM schemas. They show how a forward-deployed
engineer can make a customer-specific mapping explicit, versioned, reviewable, and
covered by tests. They do not grant a customer packet permission to bypass the
human-review or rule-activation controls.
