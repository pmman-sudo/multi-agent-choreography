# Multi-agent choreography for DevOps incident triage

Does a team make better decisions when monitoring alerts repeat? Compare a single agent, two supervised specialists and a debate with a judge. A fourth run gives one agent the same scoring rules as the debate.

**Finding** — Debate and the single-agent control both got 14 of 16 cases right. The control averaged 7.62 microseconds per case against 16.04 for debate. [Read the research report](REPORT.md) for the decision guide, limitations and failure analysis.

## Run locally

Use Python 3.12 from this directory. The project uses only the standard library. All agents are deterministic, run in one process and use a shared runbook. No API keys, network calls or changes to infrastructure.

```sh
python -m unittest -v
python benchmark.py
python -c "from choreography import run; from pprint import pprint; pprint(run('debate', ['writes failed'] * 3 + ['oom killed']))"
```

The example shows two proposals, two challenges and a judge selecting memory pressure. Replace `debate` with `single`, `supervisor` or `control` to inspect another trace.

## Reproduce the comparison

```sh
python benchmark.py --repeats 15 --batch 200 --hourly 0.05 --out local-results.json
```

Compare the summary with [results.json](results.json). Timings vary by machine. Each sample is a case ID, total wall nanoseconds and total CPU nanoseconds for one batch. The examples contain all predictions and messages. The hourly rate is an illustrative USD per CPU-hour. No billing service is involved.

- [choreography.py](choreography.py) implements the runbook, agents, message log and stopping rules.
- [incidents.json](incidents.json) holds synthetic case IDs, signal lists and expected decisions. Only signals enter the agents.
- [benchmark.py](benchmark.py) rotates execution order and measures each implementation.
- [test_choreography.py](test_choreography.py) checks routing, debate, escalation, timing arithmetic and the saved predictions.
- [GitHub Actions](.github/workflows/checks.yml) runs tests and a short benchmark on push and pull request.

To add a case, use a unique ID and choose an expected cause or `ask` before inspecting outputs. Regenerate the snapshot with `python benchmark.py --out results.json`, review changed predictions and update the report before committing.
