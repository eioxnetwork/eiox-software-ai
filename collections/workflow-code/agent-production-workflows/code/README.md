# Offline workflow reference lab

This is an **independent illustrative reconstruction**, built from high-level patterns in the user-supplied ULTRON/Androo reference video. It is not the creator's source code, a verified account of the creator's agent internals, or an app integration. It performs no autonomous LLM reasoning, online research, API calls, publishing, payments, messaging, or shipment. The fixture businesses, orders, approval decisions, and research assumptions are fictional. The video's financial claims are not used as results.

Asset type: runnable Python workflow reference and original SVG asset examples. Practical use: explore coordinator/worker scheduling, business rooms, research-to-production handoffs, review gates, and isolated order queues. An optional CommandCenter reference connection is just a tag, not a required platform or classification.

## Run without installation

Python 3.9 or later, standard library only. Run from this directory. Use a new state directory for a fresh run:

```sh
python3 replay.py replay --state my-run --events fixtures/demo.json
python3 replay.py snapshot --state my-run
python3 replay.py timeline --state my-run
python3 replay.py save --state my-run --output my-checkpoint
python3 replay.py snapshot --state my-checkpoint
python3 replay.py export --state my-run --output my-export
python3 -m unittest discover -s tests -v
```

Every accepted event automatically saves `state.json`. Reopening means passing the same directory to a new process. `save` creates a portable checkpoint with referenced assets. `export` additionally writes `dashboard.json` and `timeline.json`. Destinations must be new directories outside the active state directory. Replay stops at the first error, returns exit code 2, and retains earlier committed events. Fix the event and replay: already accepted identical events are harmless duplicates. Reusing an event ID with changed content fails.

The included `demo-output/` is a completed, reopenable export. Its `dashboard.json` exposes per-business tasks, dependencies, worker assignments, approvals, order state, and counts. Its timeline retains the simulated production error and retry. There are no revenue, sales, conversion, or profit metrics. `demo-in-progress/` is a second portable checkpoint showing actual queued, review, and error states. Apply the full fixture to it to complete the remaining work; accepted events will be skipped. All artifact paths resolve relative to their checkpoint directory.

## Reuse the workflows

`workflows.py` provides three reusable flows through `workflow_events(store_id, workflow_id, kind, title, retry_production=False)` and a reusable `order_events(...)` sequence. Kinds are `product`, `thumbnail`, and `sprite`. Register each store once. Use a new workflow ID for every design revision.

1. **Original print product and mock Etsy order:** fictional customer constraints → original design brief → sun-and-orbit print SVG → review record → explicit approval → mock listing JSON → store-scoped order fulfillment manifest.
2. **Thumbnail service:** fictional tutorial needs → original title-card brief → 1280 × 720 thumbnail SVG → review and approval → service draft → local delivery manifest. The demo intentionally fails production once and retries it.
3. **Game asset pack:** fictional game needs → original sprite brief → transparent 512 × 128 sprite sheet with four 128 × 128 frames → review and approval → asset-pack draft → local delivery manifest.

These are deterministic starter templates, not generalized image generation. They expose real vector artifacts, not promises of future work. Product and thumbnail titles are customizable. A different visual concept requires editing `render_svg()` and the brief template. Research notes are explicitly demo assumptions. They do not scrape or reproduce competitor designs. Inspect or adapt the SVGs before using them in a real product.

Module example (stop before simulated approval to inspect work yourself):

```python
from replay import Replay
from workflows import workflow_events

engine = Replay("custom-run")
engine.apply({
    "event_id": "studio.register", "type": "store.register", "store_id": "studio",
    "actor": {"role": "coordinator", "name": "Local coordinator"},
    "data": {"name": "Fictional Print Studio", "room": "Print room"},
})
events = workflow_events("studio", "print-v1", "product", "A LITTLE SPACE")
for event in events:
    if event["type"] == "approval.grant":
        break
    engine.apply(event)
print(engine.snapshot())
```

After inspecting the original brief, SVG, and review record, author an approval event with the appropriate store and publishing task ID:

```json
{
  "event_id": "studio.print-v1.operator-approval",
  "type": "approval.grant",
  "store_id": "studio",
  "task_id": "print-v1:publish",
  "actor": {"role": "human", "name": "Your local operator name"},
  "data": {"note": "Reviewed these artifacts and approve a local listing draft."}
}
```

Save it to JSON and apply it using `replay --events approval.json`, then apply the publishing start/finish/accept events after the builder's approval event. The bundled demo contains a clearly marked **simulated** human decision; do not mistake replaying that fixture for obtaining an actual person's approval.

## Behavior and boundaries

The coordinator registers stores, queues workflows, starts workers, and retries errors. Named worker roles produce research notes, briefs, original assets, review records, and listing drafts. Task states are `queued → running → review → complete`; failure produces `error`, and an explicit coordinator retry returns it to `queued`. Dependencies open only after completion, and a task gets at most three attempts. Review acceptance and order quality checks require the reviewer role.

Publishing tasks require an explicit `human` approval event after prerequisite review. Approval is bound to the store, immutable workflow ID, and hashes of the prerequisite files. The gate is rechecked at start, finish, and acceptance; edits invalidate the approval. Listing output always says `approved_draft` and `published: false`. There is no live publishing operation. Actor roles are local assertions, **not authentication or an enterprise authorization system**.

Orders progress `placed → producing → review → ready → fulfilled`, referencing an approved draft in the same store. Identical order IDs in different stores remain isolated. Fulfillment writes a local manifest; it does not deliver anything to a customer. There are no credential fields.

Files are atomically replaced after event validation, with relative artifact paths checked against the state directory. This is a small **single-writer** local runner, not a concurrent worker server. Do not run simultaneous writers or hand-edit `state.json`. A crash after an asset write but before the state save can leave an unreferenced deterministic file; replay safely replaces it. Checkpoints copy only committed references. The event journal records accepted events in sequence, not fabricated wall-clock timestamps; rejected events are surfaced to the caller and do not enter the accepted timeline.

## Included evidence

`tests/test_replay.py` tests dependencies through running/review states, failure persistence and retry limits, duplicate handling across reopening, approval timing and artifact changes, role checks, same-ID cross-store order isolation, order transitions, generated SVG/XML validity, output paths, and portable checkpoints. `verification.json` records the actual CLI smoke run and test result for this delivery. Source anchors and visual evidence live in the parent study directory.
