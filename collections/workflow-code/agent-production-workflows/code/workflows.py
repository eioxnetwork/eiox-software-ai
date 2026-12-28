"""Reusable deterministic event builders for three independent fictional businesses.

These fixtures explicitly include a simulated human decision. In real local use,
stop before approval.grant, inspect outputs, then author that event yourself.
"""
import argparse
from pathlib import Path
from replay import STEPS, digest, encoded, identifier


def workflow_events(store_id, workflow_id, kind, title, retry_production=False):
    """Research -> original brief -> production -> review -> approved listing draft.

    Reuse with a fresh workflow_id for each revision. The caller registers the store
    once and can omit the final approval/publish events to pause for manual review.
    """
    identifier(store_id)
    identifier(workflow_id)
    events = []

    def add(event_type, role, task=None, data=None):
        event = {"event_id": "workflow-" + digest([store_id, workflow_id, len(events) + 1]), "type": event_type,
                 "actor": {"role": role, "name": "Fictional operator" if role == "human" else role},
                 "store_id": store_id}
        if task:
            event["task_id"] = f"{workflow_id}:{task}"
        if data:
            event["data"] = data
        events.append(event)

    add("workflow.queue", "coordinator", data={"workflow_id": workflow_id, "kind": kind, "title": title})
    for step, role in STEPS:
        if step == "publish":
            add("approval.grant", "human", step, {"note": "SIMULATED DEMO decision: approved for local draft only."})
        add("task.start", "coordinator", step)
        if step == "produce" and retry_production:
            add("task.fail", role, step, {"error": "Simulated interrupted render; no artifact was committed."})
            add("task.retry", "coordinator", step)
            add("task.start", "coordinator", step)
        add("task.finish", role, step)
        add("task.accept", "reviewer", step)
    return events


def order_events(store_id, workflow_id, order_id="sample-order-001"):
    """Store-scoped local fulfillment; no payment, external shipment, or email."""
    for value in [store_id, workflow_id, order_id]:
        identifier(value)
    events = [{"type": "order.place", "actor": {"role": "coordinator", "name": "coordinator"},
               "data": {"listing_task_id": f"{workflow_id}:publish"}}]
    for state in ["producing", "review", "ready", "fulfilled"]:
        role = "reviewer" if state == "ready" else "fulfillment"
        events.append({"type": "order.advance", "actor": {"role": role, "name": role}, "data": {"state": state}})
    for index, event in enumerate(events):
        event.update(event_id="order-" + digest([store_id, order_id, index + 1]), store_id=store_id, order_id=order_id)
    return events


def demo_events():
    events = []
    businesses = [
        ("orbit-print", "Quiet Orbit Prints", "Product design room", "orbit-01", "product", "A LITTLE SPACE"),
        ("garden-thumbnails", "Orbital Garden Studio", "Thumbnail room", "garden-01", "thumbnail", "Build a tiny world"),
        ("fern-game-assets", "Fern Pixel Workshop", "Game asset room", "explorer-01", "sprite", "Fern Explorer"),
    ]
    for store_id, name, room, workflow_id, kind, title in businesses:
        events.append({"event_id": f"{store_id}.register", "type": "store.register", "store_id": store_id,
                       "actor": {"role": "coordinator", "name": "coordinator"}, "data": {"name": name, "room": room}})
        events.extend(workflow_events(store_id, workflow_id, kind, title, retry_production=kind == "thumbnail"))
        events.extend(order_events(store_id, workflow_id))
    # Delivery repeats are intentionally harmless, including after process restart.
    events.append(events[0].copy())
    return events


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    Path(args.output).write_text(encoded(demo_events()), encoding="utf-8")
