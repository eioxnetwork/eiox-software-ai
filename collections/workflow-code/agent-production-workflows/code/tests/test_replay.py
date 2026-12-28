import copy
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from replay import Replay, WorkflowError, identifier, safe_path
from workflows import demo_events, order_events, workflow_events


class ReplayIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.engine = Replay(self.base / "active")
        self.register("alpha")

    def register(self, store):
        self.engine.apply({"event_id": store + ".register", "type": "store.register", "store_id": store,
                           "actor": {"name": "coordinator", "role": "coordinator"}})

    def event(self, kind, role="coordinator", task="design:research", store="alpha", data=None, suffix="test"):
        return {"event_id": f"{store}.{suffix}", "type": kind, "store_id": store, "task_id": task,
                "actor": {"role": role, "name": role}, "data": data or {}}

    def flow(self, store="alpha", retry=False):
        return workflow_events(store, "design", "product", "ORBIT STUDY", retry)

    def replay(self, events):
        for event in events:
            self.engine.apply(event)

    def task(self, task="design:research", store="alpha"):
        return self.engine.state["stores"][store]["tasks"][task]

    def test_dependencies_only_open_after_completion(self):
        events = self.flow()
        self.replay(events[:1])
        premature = self.event("task.start", task="design:brief")
        for preceding in [None, events[1], events[2]]:
            if preceding:
                self.engine.apply(preceding)
            before = copy.deepcopy(self.engine.state)
            with self.assertRaises(WorkflowError):
                self.engine.apply(premature)
            self.assertEqual(before, self.engine.state)
        self.engine.apply(events[3])
        self.engine.apply(premature)
        self.assertEqual(self.task("design:brief")["state"], "running")

    def test_retry_persists_failure_then_recovers(self):
        events = self.flow(retry=True)
        fail_index = next(i for i, e in enumerate(events) if e["type"] == "task.fail")
        self.replay(events[:fail_index + 1])
        self.assertEqual(self.task("design:produce")["state"], "error")
        self.assertFalse(self.task("design:produce")["artifacts"])
        self.engine = Replay(self.engine.root)
        self.assertIn("interrupted", self.task("design:produce")["error"])
        self.replay(events[fail_index + 1:])
        task = self.task("design:produce")
        self.assertEqual((task["state"], task["attempts"]), ("complete", 2))
        self.assertEqual(len(task["artifacts"]), 1)
        self.assertTrue(any(e["event"]["type"] == "task.fail" for e in self.engine.state["events"]))

    def test_retry_limit(self):
        self.engine.apply(self.flow()[0])
        for attempt in range(3):
            self.engine.apply(self.event("task.start", suffix=f"start{attempt}"))
            self.engine.apply(self.event("task.fail", "researcher", data={"error": "fixture failure"}, suffix=f"fail{attempt}"))
            retry = self.event("task.retry", suffix=f"retry{attempt}")
            if attempt < 2:
                self.engine.apply(retry)
            else:
                with self.assertRaisesRegex(WorkflowError, "limit"):
                    self.engine.apply(retry)

    def test_duplicate_idempotence_survives_reopen_and_conflicts_fail(self):
        events = self.flow()
        self.replay(events)
        self.engine = Replay(self.engine.root)
        before = copy.deepcopy(self.engine.state)
        for event in events:
            self.assertTrue(self.engine.apply(event)["duplicate"])
        self.assertEqual(before, self.engine.state)
        changed = copy.deepcopy(events[0])
        changed["data"]["title"] = "Changed title"
        with self.assertRaisesRegex(WorkflowError, "different content"):
            self.engine.apply(changed)

    def test_explicit_approval_before_any_listing_artifact(self):
        events = self.flow()
        i = next(i for i, e in enumerate(events) if e["type"] == "approval.grant")
        self.replay(events[:i])
        with self.assertRaisesRegex(WorkflowError, "approval"):
            self.engine.apply(events[i + 1])
        self.assertFalse(list(self.engine.root.rglob("publish.json")))
        bad = copy.deepcopy(events[i])
        bad["actor"]["role"] = "coordinator"
        with self.assertRaisesRegex(WorkflowError, "human"):
            self.engine.apply(bad)
        self.replay(events[i:])
        listing = json.loads(safe_path(self.engine.root, self.task("design:publish")["artifacts"][0]).read_text())
        self.assertEqual(listing["status"], "approved_draft")
        self.assertFalse(listing["published"])
        self.assertIsNone(listing["external_listing_id"])

    def test_approval_rejects_changed_artifact(self):
        events = self.flow()
        i = next(i for i, e in enumerate(events) if e["type"] == "approval.grant")
        self.replay(events[:i + 1])
        artifact = safe_path(self.engine.root, self.task("design:produce")["artifacts"][0])
        artifact.write_text(artifact.read_text() + "<!-- edited -->")
        with self.assertRaisesRegex(WorkflowError, "unchanged artifacts"):
            self.engine.apply(events[i + 1])
        publish = next(t for t in self.engine.snapshot()["rooms"][0]["tasks"] if t["step"] == "publish")
        self.assertTrue(publish["approval_required"])

    def test_listing_acceptance_checks_approval_again(self):
        events = self.flow()
        self.replay(events[:-1])
        artifact = safe_path(self.engine.root, self.task("design:produce")["artifacts"][0])
        artifact.write_text(artifact.read_text() + "<!-- edited after listing draft -->")
        with self.assertRaisesRegex(WorkflowError, "unchanged artifacts"):
            self.engine.apply(events[-1])

    def test_cross_store_approval_and_order_isolation(self):
        self.register("beta")
        self.replay(self.flow("alpha"))
        beta_events = self.flow("beta")
        i = next(i for i, e in enumerate(beta_events) if e["type"] == "approval.grant")
        self.replay(beta_events[:i])
        with self.assertRaisesRegex(WorkflowError, "approval"):
            self.engine.apply(beta_events[i + 1])
        self.replay(beta_events[i:])
        alpha, beta = order_events("alpha", "design"), order_events("beta", "design")
        self.replay(alpha)
        self.engine.apply(beta[0])
        stores = self.engine.state["stores"]
        self.assertEqual(stores["alpha"]["orders"]["sample-order-001"]["state"], "fulfilled")
        self.assertEqual(stores["beta"]["orders"]["sample-order-001"]["state"], "placed")
        wrong = copy.deepcopy(beta[1])
        wrong["data"]["state"] = "fulfilled"
        with self.assertRaisesRegex(WorkflowError, "transition"):
            self.engine.apply(wrong)
        self.register("empty")
        foreign = copy.deepcopy(alpha[0])
        foreign.update(event_id="foreign-order", store_id="empty")
        with self.assertRaisesRegex(WorkflowError, "this store"):
            self.engine.apply(foreign)

    def test_artifacts_valid_and_portable_export(self):
        self.engine = Replay(self.base / "demo")
        self.replay(demo_events())
        for store in self.engine.state["stores"].values():
            for task in store["tasks"].values():
                for relative in task["artifacts"]:
                    path = safe_path(self.engine.root, relative)
                    self.assertTrue(path.is_file())
                    if path.suffix == ".svg":
                        self.assertTrue(ET.parse(path).getroot().tag.endswith("svg"))
                    else:
                        self.assertIsInstance(json.loads(path.read_text()), dict)
        self.engine.checkpoint(self.base / "export", exports=True)
        reopened = Replay(self.base / "export")
        self.assertEqual(reopened.snapshot(), self.engine.snapshot())
        self.assertTrue((reopened.root / "dashboard.json").is_file())
        self.assertEqual(len(json.loads((reopened.root / "timeline.json").read_text())), 72)
        for relative in ["../../escape.svg", "/tmp/escape.svg"]:
            with self.assertRaises(WorkflowError):
                safe_path(self.engine.root, relative)

    def test_unsafe_workflow_path_rejected_without_mutation(self):
        event = self.flow()[0]
        event["data"]["workflow_id"] = "../escape"
        before = copy.deepcopy(self.engine.state)
        with self.assertRaises(WorkflowError):
            self.engine.apply(event)
        self.assertEqual(self.engine.state, before)

    def test_wrong_role_and_early_approval_rejected(self):
        self.engine.apply(self.flow()[0])
        early = self.event("approval.grant", "human", "design:publish", data={"note": "too early"})
        with self.assertRaisesRegex(WorkflowError, "completed review"):
            self.engine.apply(early)
        self.engine.apply(self.flow()[1])
        wrong = self.event("task.finish", "publisher")
        with self.assertRaisesRegex(WorkflowError, "Assigned worker"):
            self.engine.apply(wrong)

    def test_malformed_event_type_is_a_domain_error(self):
        malformed = self.event(None)
        with self.assertRaisesRegex(WorkflowError, "type must be a string"):
            self.engine.apply(malformed)

    def test_reusable_builder_event_ids_are_bounded_and_unambiguous(self):
        first = workflow_events("a.b", "c", "product", "Test")
        second = workflow_events("a", "b.c", "product", "Test")
        self.assertFalse({e["event_id"] for e in first} & {e["event_id"] for e in second})
        long = workflow_events("s" * 96, "w" * 96, "sprite", "Test")
        long += order_events("s" * 96, "w" * 96, "o" * 96)
        for event in long:
            self.assertEqual(identifier(event["event_id"]), event["event_id"])


if __name__ == "__main__":
    unittest.main()
