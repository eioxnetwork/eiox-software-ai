"""Independent offline reference reconstruction; no LLM, network, or marketplace API.

Python 3.9+ standard library. Event actors are declared fixture roles, not authenticated
identities. Human approval is an explicit local record, never a live publishing action.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from xml.sax.saxutils import escape

NOTICE = "Independent illustrative reconstruction; fictional data; no autonomous LLM or verified creator internals."
STEPS = [("research", "researcher"), ("brief", "designer"), ("produce", "producer"),
         ("review", "reviewer"), ("publish", "publisher")]
KINDS = {"product", "thumbnail", "sprite"}


class WorkflowError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise WorkflowError(message)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", value),
            "IDs must be safe, nonempty identifiers (maximum 96 characters)")
    return value


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def digest(value):
    return hashlib.sha256(encoded(value).encode()).hexdigest()


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def safe_path(root, relative):
    require(not Path(relative).is_absolute() and ".." not in Path(relative).parts,
            "Artifact path must be relative and cannot traverse directories")
    result = (root / relative).resolve()
    require(root.resolve() in result.parents, "Artifact path escapes output directory")
    return result


class Replay:
    """Single-writer deterministic event reducer, automatically saved after each event.

    A rejected event changes neither state nor the accepted timeline. Reusing an event
    ID with the same content is a no-op; changing its content is an error. Completed
    tasks and briefs are immutable: revisions use a new workflow ID and fresh approval.
    """
    def __init__(self, directory):
        self.root = Path(directory).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        state_file = self.root / "state.json"
        self.state = json.loads(state_file.read_text()) if state_file.exists() else {
            "schema_version": 1, "notice": NOTICE, "stores": {}, "events": []}
        require(self.state.get("schema_version") == 1, "Unsupported state schema")

    def apply(self, event):
        require(isinstance(event, dict), "Event must be a JSON object")
        event_id = identifier(event.get("event_id"))
        for prior in self.state["events"]:
            if prior["event"]["event_id"] == event_id:
                require(prior["event"] == event, "Event ID reused with different content")
                return {"event_id": event_id, "duplicate": True}
        state, writes = copy.deepcopy(self.state), {}
        self._reduce(state, event, writes)
        state["events"].append({"seq": len(state["events"]) + 1,
                                "event": copy.deepcopy(event), "outcome": "applied"})
        # Validate every destination before producing files. Assets are deterministic;
        # a crash before state save may leave an unreferenced file, safely replaced on replay.
        paths = [(safe_path(self.root, name), content) for name, content in writes.items()]
        for path, content in paths:
            atomic_write(path, content)
        atomic_write(self.root / "state.json", encoded(state))
        self.state = state
        return {"event_id": event_id, "duplicate": False}

    def _reduce(self, state, event, writes):
        kind, actor = event.get("type"), event.get("actor", {})
        require(isinstance(kind, str), "Event type must be a string")
        require(isinstance(actor, dict) and isinstance(actor.get("name"), str)
                and actor["name"].strip(), "Actor needs a name and role")
        role, sid = actor.get("role"), identifier(event.get("store_id"))
        data = event.get("data", {})
        require(isinstance(data, dict), "Event data must be an object")
        if kind == "store.register":
            require(role == "coordinator", "Only coordinator can register stores")
            require(sid not in state["stores"], "Store already exists")
            state["stores"][sid] = {"name": data.get("name", sid), "room": data.get("room", sid),
                                   "workflows": {}, "tasks": {}, "orders": {}, "approvals": {}}
            return
        require(sid in state["stores"], "Unknown store")
        store = state["stores"][sid]
        if kind == "workflow.queue":
            require(role == "coordinator", "Only coordinator can queue workflows")
            wid = identifier(data.get("workflow_id"))
            require(wid not in store["workflows"], "Workflow already exists; use a new ID for revisions")
            require(data.get("kind") in KINDS, "Unknown workflow kind")
            title = data.get("title")
            require(isinstance(title, str) and 0 < len(title) <= 120, "Title required (maximum 120 characters)")
            store["workflows"][wid] = copy.deepcopy(data)
            for index, (step, assigned_role) in enumerate(STEPS):
                tid = f"{wid}:{step}"
                store["tasks"][tid] = {"id": tid, "workflow_id": wid, "step": step,
                    "role": assigned_role, "state": "queued", "attempts": 0, "max_attempts": 3,
                    "dependencies": [f"{wid}:{STEPS[index-1][0]}"] if index else [],
                    "error": None, "artifacts": []}
            return
        if kind.startswith("order."):
            oid = identifier(event.get("order_id"))
            if kind == "order.place":
                require(role == "coordinator", "Only coordinator can accept an order")
                require(oid not in store["orders"], "Order already exists in this store")
                listing = store["tasks"].get(data.get("listing_task_id"), {})
                require(listing.get("step") == "publish" and listing.get("state") == "complete",
                        "Order needs a completed approved listing draft in this store")
                store["orders"][oid] = {"id": oid, "listing_task_id": listing["id"],
                    "state": "placed", "fictional": True, "artifact": None}
            elif kind == "order.advance":
                require(oid in store["orders"], "Unknown order in this store")
                order = store["orders"][oid]
                transitions = {"placed": "producing", "producing": "review", "review": "ready", "ready": "fulfilled"}
                target = data.get("state")
                require(target == transitions.get(order["state"]) and target is not None,
                        "Invalid order transition")
                require(role == ("reviewer" if target == "ready" else "fulfillment"),
                        "Wrong role for order transition")
                order["state"] = target
                if target == "fulfilled":
                    path = f"artifacts/{sid}/orders/{oid}/fulfillment.json"
                    order["artifact"] = path
                    listing = store["tasks"][order["listing_task_id"]]
                    writes[path] = encoded({"notice": NOTICE, "store_id": sid, "order_id": oid,
                        "mode": "local_simulation", "listing_artifacts": listing["artifacts"],
                        "delivery": "Local manifest only; nothing shipped, sent, or sold."})
            else:
                raise WorkflowError("Unsupported order event")
            return
        tid = event.get("task_id")
        require(tid in store["tasks"], "Unknown task in this store")
        task = store["tasks"][tid]
        dependencies = [store["tasks"][dep] for dep in task["dependencies"]]
        ready = all(dep["state"] == "complete" for dep in dependencies)
        if kind == "approval.grant":
            require(role == "human", "Publishing approval requires an explicit human role")
            require(task["step"] == "publish" and task["state"] == "queued" and ready,
                    "Approve the queued publishing task after completed review")
            require(isinstance(data.get("note"), str) and data["note"].strip(), "Approval note required")
            store["approvals"][tid] = {"by": actor["name"], "note": data["note"],
                "event_id": event["event_id"], "evidence_hash": self._evidence(store, task)}
        elif kind == "task.start":
            require(role == "coordinator", "Coordinator schedules worker starts")
            require(task["state"] == "queued" and ready, "Task must be queued with completed dependencies")
            if task["step"] == "publish":
                self._check_approval(store, task)
            require(task["attempts"] < task["max_attempts"], "Retry limit reached")
            task.update(state="running", attempts=task["attempts"] + 1)
        elif kind == "task.finish":
            require(role == task["role"] and task["state"] == "running", "Assigned worker must finish running task")
            if task["step"] == "publish":
                self._check_approval(store, task)
            path, content = self._artifact(sid, store, task)
            writes[path] = content
            task.update(state="review", artifacts=[path], error=None)
        elif kind == "task.accept":
            require(role == "reviewer" and task["state"] == "review", "Reviewer accepts tasks awaiting review")
            if task["step"] == "publish":
                self._check_approval(store, task)
            task["state"] = "complete"
        elif kind == "task.fail":
            require(role == task["role"] and task["state"] == "running", "Assigned worker may fail a running task")
            require(isinstance(data.get("error"), str) and data["error"].strip(), "Error message required")
            task.update(state="error", error=data["error"])
        elif kind == "task.retry":
            require(role == "coordinator" and task["state"] == "error", "Coordinator retries failed tasks")
            require(task["attempts"] < task["max_attempts"], "Retry limit reached")
            task["state"] = "queued"
        else:
            raise WorkflowError("Unsupported event; live publishing is not implemented")

    def _evidence(self, store, task):
        # Briefs/tasks are immutable after completion; workflow ID identifies a revision.
        related = [t for t in store["tasks"].values()
                   if t["workflow_id"] == task["workflow_id"] and t["step"] != "publish"]
        hashes = {}
        for item in related:
            for path in item["artifacts"]:
                hashes[path] = hashlib.sha256(safe_path(self.root, path).read_bytes()).hexdigest()
        return digest({"workflow": store["workflows"][task["workflow_id"]], "files": hashes})

    def _check_approval(self, store, task):
        approval = store["approvals"].get(task["id"], {})
        require(approval.get("evidence_hash") == self._evidence(store, task),
                "Explicit approval required for this store, workflow, and unchanged artifacts")

    def _artifact(self, sid, store, task):
        workflow, step = store["workflows"][task["workflow_id"]], task["step"]
        prefix = f"artifacts/{sid}/{task['workflow_id']}/{step}"
        common = {"notice": NOTICE, "store_id": sid, "workflow_id": task["workflow_id"], "title": workflow["title"]}
        if step == "research":
            data = {**common, "asset_type": "research_note", "method": "Fictional customer constraints; no competitor copying",
                "observations": ["Readable at small sizes", "Limited palette", "Original geometric motif"],
                "evidence_status": "Demo assumptions, not market research or verified demand",
                "practical_use": "Turn a customer need into explicit production constraints"}
        elif step == "brief":
            data = {**common, "asset_type": "original_design_brief", "kind": workflow["kind"],
                "constraints": ["Original shapes drawn in this package", "No third-party marks or copied compositions"],
                "concept": {"product": "A new sun-and-orbit desk print", "thumbnail": "An original orbital-garden tutorial title card",
                            "sprite": "An original four-frame geometric explorer sprite"}[workflow["kind"]],
                "practical_use": "Provide a reusable handoff from research to production"}
        elif step == "produce":
            return prefix + ".svg", render_svg(workflow["kind"], workflow["title"])
        elif step == "review":
            data = {**common, "asset_type": "review_record", "evidence_hash": self._evidence(store, task),
                "checklist": ["Inspect original geometry", "Check readability and dimensions", "Confirm listing stays local"],
                "review_scope": "Illustrative fixture review; user must inspect assets for real use"}
        else:
            producer = store["tasks"][f"{task['workflow_id']}:produce"]
            data = {**common, "asset_type": "mock_listing", "status": "approved_draft", "channel": "mock_etsy" if workflow["kind"] == "product" else "mock_asset_service",
                "description": "Original fictional demonstration asset; no actual marketplace listing.",
                "asset_paths": producer["artifacts"], "approval": store["approvals"][task["id"]],
                "price": None, "external_listing_id": None, "published": False}
        return prefix + ".json", encoded(data)

    def snapshot(self):
        rooms = []
        for sid, store in sorted(self.state["stores"].items()):
            tasks = copy.deepcopy(sorted(store["tasks"].values(),
                key=lambda t: (t["workflow_id"], [step for step, _ in STEPS].index(t["step"]))))
            for task in tasks:
                blocked = [d for d in task["dependencies"] if store["tasks"][d]["state"] != "complete"]
                task["blocked_by"] = blocked
                approval_valid = False
                if task["step"] == "publish" and task["id"] in store["approvals"]:
                    try:
                        self._check_approval(store, task)
                        approval_valid = True
                    except (WorkflowError, OSError):
                        pass
                task["approval_required"] = task["step"] == "publish" and not approval_valid
                task["approval_valid"] = approval_valid if task["step"] == "publish" else None
            rooms.append({"store_id": sid, "name": store["name"], "room": store["room"], "tasks": tasks,
                "orders": copy.deepcopy(sorted(store["orders"].values(), key=lambda o: o["id"])),
                "counts": {s: sum(t["state"] == s for t in tasks) for s in ["queued", "running", "review", "complete", "error"]},
                "agents": [{"role": role, "assigned_room": store["room"], "home_function": step,
                            "current_assignments": [t["id"] for t in tasks if t["role"] == role and t["state"] == "running"]}
                           for step, role in STEPS]})
        return {"notice": NOTICE, "coordinator": {"role": "coordinator", "function": "Schedule ready tasks; isolate store work; record retries"},
                "event_count": len(self.state["events"]), "rooms": rooms}

    def checkpoint(self, destination, exports=False):
        target = Path(destination).resolve()
        require(target != self.root and self.root not in target.parents, "Checkpoint must be outside active state directory")
        require(not target.exists(), "Checkpoint destination must not already exist")
        # Copy committed references only, validating their paths before creating output.
        paths = {p for s in self.state["stores"].values() for t in s["tasks"].values() for p in t["artifacts"]}
        paths |= {o["artifact"] for s in self.state["stores"].values() for o in s["orders"].values() if o["artifact"]}
        sources = [(p, safe_path(self.root, p)) for p in sorted(paths)]
        require(all(source.is_file() for _, source in sources), "A referenced artifact is missing")
        target.mkdir(parents=True)
        for relative, source in sources:
            output = safe_path(target, relative)
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, output)
        atomic_write(target / "state.json", encoded(self.state))
        if exports:
            atomic_write(target / "dashboard.json", encoded(self.snapshot()))
            atomic_write(target / "timeline.json", encoded(self.state["events"]))


def render_svg(kind, title):
    """Code-native original vector assets; no reference image or external font inputs."""
    title = escape(title)
    if kind == "product":
        return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1600" viewBox="0 0 1200 1600">
<title>{title}</title><desc>Original geometric sun and orbit print; fictional demonstration.</desc>
<rect width="1200" height="1600" fill="#f2e8cf"/><rect x="65" y="65" width="1070" height="1470" rx="35" fill="none" stroke="#183c40" stroke-width="4"/>
<circle cx="600" cy="610" r="225" fill="#df7547"/><ellipse cx="600" cy="610" rx="440" ry="145" fill="none" stroke="#183c40" stroke-width="16" transform="rotate(-27 600 610)"/>
<circle cx="958" cy="440" r="31" fill="#183c40"/><path d="M220 1100h760M300 1140h600" stroke="#183c40" stroke-width="4"/>
<text x="600" y="1260" text-anchor="middle" font-family="sans-serif" font-size="54" fill="#183c40">{title}</text>
<text x="600" y="1340" text-anchor="middle" font-family="sans-serif" font-size="25" letter-spacing="7" fill="#183c40">MAKE ROOM TO GROW</text></svg>\n'''
    if kind == "thumbnail":
        return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
<title>{title}</title><desc>Original title-card composition, fictional tutorial.</desc>
<rect width="1280" height="720" fill="#132b37"/><circle cx="1010" cy="340" r="250" fill="#bde394"/>
<ellipse cx="1010" cy="340" rx="160" ry="235" fill="none" stroke="#234b4c" stroke-width="7" transform="rotate(35 1010 340)"/>
<path d="M1010 510V260M1010 390q-140-110-145-30q30 90 145 30M1010 330q100-130 130-50q-10 80-130 50" fill="#f4d488" stroke="#234b4c" stroke-width="12"/>
<rect x="60" y="70" width="240" height="48" rx="12" fill="#f4d488"/><text x="80" y="103" font-family="sans-serif" font-size="25" fill="#132b37">FICTIONAL DEMO</text>
<text x="60" y="290" font-family="sans-serif" font-weight="bold" font-size="78" fill="#fff4db">ORBITAL</text><text x="60" y="385" font-family="sans-serif" font-weight="bold" font-size="78" fill="#bde394">GARDEN</text>
<text x="65" y="490" font-family="sans-serif" font-size="30" fill="#fff4db">{title}</text></svg>\n'''
    frames = []
    for i, offset in enumerate([0, -3, 0, 3]):
        x = i * 128
        frames.append(f'<g transform="translate({x} {offset})"><path d="M42 38h44v43H42z" fill="#e9bb76"/><path d="M48 25h32v25H48z" fill="#9bd4b6"/><path d="M48 83h12v20H48zm20 0h12v20H68z" fill="#376a71"/><path d="M28 50h12v35H28zm60 0h12v35H88z" fill="#376a71"/><path d="M54 32h6v6h-6zm15 0h6v6h-6z" fill="#173747"/></g>')
    return '<svg xmlns="http://www.w3.org/2000/svg" width="512" height="128" viewBox="0 0 512 128" shape-rendering="crispEdges"><title>' + title + '</title><desc>Original transparent four-frame explorer sprite sheet; 128 by 128 per frame, left to right.</desc>' + ''.join(frames) + '</svg>\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["replay", "snapshot", "timeline", "save", "export"])
    parser.add_argument("--state", required=True, help="Persistent state directory; reopen by reusing this path")
    parser.add_argument("--events", help="JSON event list (or one event)")
    parser.add_argument("--output", help="New checkpoint/export directory")
    args = parser.parse_args(argv)
    try:
        engine = Replay(args.state)
        if args.command == "replay":
            require(args.events, "--events is required")
            events = json.loads(Path(args.events).read_text())
            if isinstance(events, dict):
                events = [events]
            require(isinstance(events, list), "Events must be an object or list")
            results = [engine.apply(event) for event in events]
            print(encoded({"applied": sum(not r["duplicate"] for r in results),
                           "duplicates": sum(r["duplicate"] for r in results), "state": str(engine.root)}), end="")
        elif args.command in {"save", "export"}:
            require(args.output, "--output is required")
            engine.checkpoint(args.output, exports=args.command == "export")
            print(encoded({"saved": args.output}), end="")
        else:
            print(encoded(engine.snapshot() if args.command == "snapshot" else engine.state["events"]), end="")
        return 0
    except (WorkflowError, OSError, json.JSONDecodeError, TypeError, KeyError) as exc:
        print(f"Replay error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
