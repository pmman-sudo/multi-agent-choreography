# Multi-agent choreography for DevOps incident triage

[![Verify choreography](https://github.com/pmman-sudo/multi-agent-choreography/actions/workflows/checks.yml/badge.svg?branch=master)](https://github.com/pmman-sudo/multi-agent-choreography/actions/workflows/checks.yml)

**If a monitor sends the same alert three times, how much weight should it carry?** I built two multi-agent workflows to see how they handle repeated alerts, then compared them with two single-agent approaches on 16 synthetic incidents.

A single agent using both scoring rules matched the debate team on every decision and took less than half the time.

[How it works](#how-it-works) · [Results](#results) · [Quick start](#quick-start) · [Project structure](#project-structure) · [Research report](REPORT.md)

## How it works

The [runbook](choreography.py) maps each alert to a possible cause and a score. Each approach sees the same alerts and returns a likely cause or asks for more evidence. The [benchmark](benchmark.py) checks the decision against the expected answer, which the agents never see.

```mermaid
flowchart TD
    A["Incident alerts"] --> B["Shared runbook"]
    B --> C["Single agent"]
    B --> D["Supervisor"]
    B --> E["Debate"]
    B --> F["Single-agent control"]
    C --> G["Count every alert"]
    D --> H["Specialists score distinct alerts"]
    E --> I["Two advocates compare scores"]
    F --> J["Apply both rules"]
    H --> K["Supervisor merges reports"]
    I --> L["Judge weighs both arguments"]
    G --> M["Likely cause or request for evidence"]
    K --> M
    L --> M
    J --> M
    M --> N["Check decision, time and cost"]
```

### One incident, two interpretations

In the [ingest case](incidents.json), the system receives three `writes failed` alerts and one `oom killed` alert.

- **Counting every alert** gives storage and memory three points each. The baseline asks for more evidence.
- **Counting distinct alerts** gives storage one point and memory three. The resource specialist flags memory pressure.

The debate judge picks **memory** after both advocates challenge each other's scores. The single-agent control reaches the same decision by applying both rules itself.

## Results

| Approach | Accuracy | Mean time per incident | Estimated CPU cost per incident (USD) |
|---|---:|---:|---:|
| **Single-agent baseline** | 13/16 (81.25%) | 4.23 µs | 5.83e-11 |
| Supervisor-worker | 13/16 (81.25%) | 10.74 µs | 1.48e-10 |
| Debate with a judge | 14/16 (87.50%) | 16.04 µs | 2.20e-10 |
| Single-agent control | 14/16 (87.50%) | 7.62 µs | 1.04e-10 |

**Compared with the baseline**, the supervisor matched its accuracy. Debate gained 6.25 percentage points but took 279.0% more time and increased estimated CPU cost by 278.3%. Neither team was faster or cheaper.

I would use the single-agent control. It matched every debate decision in 52.5% less time. [See the full baseline comparison](REPORT.md#comparison-with-the-single-agent-baseline) and [when to keep a single agent](REPORT.md#when-not-to-go-multi-agent).

These are deterministic Python agents running locally. API spend was **$0**. I estimated compute cost from measured CPU time at an illustrative $0.05 per CPU-hour. The timings do not predict hosted LLM performance.

[Cost per completion and methodology](REPORT.md#experiment) · [Raw measurements and traces](results.json) · [When to use each pattern](REPORT.md#decision-guide)

## Quick start

Use Python 3.12. The project runs offline with the standard library and needs no API keys.

```sh
git clone https://github.com/pmman-sudo/multi-agent-choreography.git
cd multi-agent-choreography
python -m unittest -v
python benchmark.py
```

The benchmark prints a summary and saves a new run to `local-results.json`. The [reference results](results.json) stay unchanged.

<details>
<summary>Trace the ingest incident step by step</summary>

```sh
python -c "from choreography import run; from pprint import pprint; pprint(run('debate', ['writes failed'] * 3 + ['oom killed']))"
```

Look for `pick`, `summary` and `trace`. Replace `debate` with `single`, `supervisor` or `control` to compare the same incident across approaches.

</details>

<details>
<summary>Reproduce the benchmark or add a case</summary>

```sh
python benchmark.py --repeats 15 --batch 200 --hourly 0.05 --out local-results.json
```

I ran 48,000 timed completions per approach. Repetition helps measure speed. Accuracy still comes from 16 unique cases.

To extend the dataset, add a unique ID, a list of signals and an expected decision to [incidents.json](incidents.json). Regenerate the reference file with `python benchmark.py --out results.json`, review the predictions, rerun the tests and update the reported figures.

</details>

## Project structure

| File | What to look for |
|---|---|
| [choreography.py](choreography.py) | Runbook, specialist routing, debate judge and stopping rules |
| [incidents.json](incidents.json) | Synthetic alerts and expected decisions |
| [benchmark.py](benchmark.py) | Timing, scoring and compute cost estimates |
| [results.json](results.json) | Saved decisions, agent messages and timing samples |
| [test_choreography.py](test_choreography.py) | 12 tests covering routing, escalation, loop detection and results |
| [.github/workflows/checks.yml](.github/workflows/checks.yml) | Tests and a short benchmark on pushes and pull requests |
| [REPORT.md](REPORT.md) | Research, error analysis and recommendations |

The report also covers [hierarchical teams and swarm handoffs](REPORT.md#decision-guide) and [cost, context sharing, loop detection and escalation](REPORT.md#operating-limits).
