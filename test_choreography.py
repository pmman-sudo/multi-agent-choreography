import json
import unittest

from benchmark import CASES, ROOT, measure
from choreography import PATTERNS, Session, StopRun, run


class ChoreographyTests(unittest.TestCase):
    def test_empty(self):
        for p in PATTERNS:
            self.assertEqual(run(p, [])["pick"], "ask")

    def test_tie(self):
        for p in PATTERNS:
            self.assertEqual(run(p, ["oom killed", "no space"])["pick"], "ask")

    def test_scope(self):
        trace = run("supervisor", ["dns failure", "writes failed"])["trace"]
        self.assertEqual(trace[1]["data"], {"storage": 1})
        self.assertEqual(trace[2]["data"], {"network": 3})

    def test_skip_idle_worker(self):
        trace = run("supervisor", ["dns failure"])["trace"]
        self.assertEqual([m["role"] for m in trace], ["supervisor", "services", "supervisor"])

    def test_repeated_alert(self):
        events = ["pool timeout"] * 3 + ["dns failure", "packet loss"]
        self.assertEqual(run("single", events)["pick"], "database")
        self.assertEqual(run("supervisor", events)["pick"], "network")
        self.assertEqual(run("debate", events)["pick"], "ask")

    def test_judge_after_cross_examination(self):
        out = run("debate", ["writes failed"] * 3 + ["oom killed"])
        self.assertEqual([m["action"] for m in out["trace"]],
                         ["propose", "propose", "challenge", "challenge", "verdict"])
        self.assertEqual(out["pick"], "memory")

    def test_control(self):
        for key, events, _ in CASES:
            self.assertEqual(run("debate", events)["pick"], run("control", events)["pick"], key)

    def test_budget(self):
        out = run("debate", ["no space"], limit=2)
        self.assertEqual(out["pick"], "ask")
        self.assertIn("budget", out["summary"])
        self.assertEqual(len(out["trace"]), 2)

    def test_loop(self):
        session = Session()
        session.send("A", "route", "B")
        session.send("B", "route", "A")
        with self.assertRaisesRegex(StopRun, "repeated"):
            session.send("A", "route", "B")

    def test_invalid_pattern(self):
        with self.assertRaises(ValueError):
            run("other", [])

    def test_measurement(self):
        report = measure(2, 5, 1)
        for p in PATTERNS:
            data = report["samples_case_wall_ns_cpu_ns"][p]
            self.assertEqual(len(data), 2 * len(CASES))
            self.assertAlmostEqual(report["summary"][p]["estimated_usd"] * 3.6e12,
                                   sum(row[2] for row in data) / len(data) / 5)

    def test_snapshot(self):
        saved = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(len(set(k for k, _, _ in CASES)), len(CASES))
        for p in PATTERNS:
            expected = {k: dict(run(p, e), expected=g) for k, e, g in CASES}
            self.assertEqual(saved["examples"][p], json.loads(json.dumps(expected)))
            hits = sum(v["pick"] == v["expected"] for v in expected.values())
            self.assertEqual(saved["summary"][p]["correct"], hits)
