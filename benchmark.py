"""Measure local work, latency and classification quality on paired inputs."""
import argparse
import json
import platform
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns, process_time_ns

from choreography import PATTERNS, run

ROOT = Path(__file__).resolve().parent
CASES = json.loads((ROOT / "incidents.json").read_text(encoding="utf-8"))


def measure(repeats, batch, hourly):
    if min(repeats, batch) < 1 or not 0 <= hourly < float("inf"):
        raise ValueError("Use positive counts and a finite nonnegative CPU rate")
    samples = {p: [] for p in PATTERNS}
    examples = {p: {} for p in PATTERNS}
    for p in PATTERNS:
        for key, events, gold in CASES:
            examples[p][key] = dict(run(p, events), expected=gold)
    for i in range(repeats):
        for j, (key, events, _) in enumerate(CASES):
            offset = (i + j) % len(PATTERNS)
            for p in PATTERNS[offset:] + PATTERNS[:offset]:
                start = perf_counter_ns()
                cpu = process_time_ns()
                for _ in range(batch):
                    run(p, events)
                cpu_ns = process_time_ns() - cpu
                wall_ns = perf_counter_ns() - start
                samples[p].append([key, wall_ns, cpu_ns])
    summary = {}
    for p, data in samples.items():
        outputs = examples[p].values()
        times = [wall / batch / 1000 for _, wall, _ in data]
        cpu_us = mean(cpu for _, _, cpu in data) / batch / 1000
        summary[p] = dict(correct=sum(x["pick"] == x["expected"] for x in outputs),
                          cases=len(outputs), escalations=sum(x["pick"] == "ask" for x in outputs),
                          mean_turns=mean(len(x["trace"]) for x in outputs),
                          mean_us=mean(times), median_batch_us=median(times),
                          cpu_us=cpu_us, estimated_usd=cpu_us * hourly / 3.6e9,
                          api_usd=0)
    return dict(python=platform.python_version(), system=platform.system(),
                repeats=repeats, batch=batch, usd_per_cpu_hour=hourly,
                summary=summary, examples=examples, samples_case_wall_ns_cpu_ns=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=15)
    parser.add_argument("--batch", type=int, default=200)
    parser.add_argument("--hourly", type=float, default=0.05)
    parser.add_argument("--out", type=Path, default=Path("local-results.json"))
    args = parser.parse_args()
    results = measure(args.repeats, args.batch, args.hourly)
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results["summary"], indent=2))
