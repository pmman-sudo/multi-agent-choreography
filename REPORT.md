# Does incident triage need a team?

I started with a question I would ask when investigating an incident. If the same alert appears three times, am I seeing three separate failures or one monitor repeating itself? I built two multi-agent workflows to see how they handled that problem. I then tested whether a single agent could make the same decisions with the same information.

## Decision guide

| Task shape | First choice | How work moves | Main risk |
|---|---|---|---|
| A short sequence with a shared state, such as checking one failed build | Single agent with tools | One owner looks up evidence and decides | An incomplete runbook |
| Independent checks across services | Supervisor-worker | A lead assigns scoped investigations and merges findings | Workers duplicate work or omit cross-service links |
| Two plausible explanations with checkable evidence | Debate and critique | Advocates propose independently, cross-examine, then a judge decides or abstains | Both rely on the same misleading source |
| Many services grouped under separate operational owners | Hierarchical teams | A lead delegates to team leads, each with its own workers. Summaries return up the tree | Each layer can drop caveats or add delay |
| The next specialist depends on the last tool result | Swarm-style handoffs | The current owner routes the task and relevant state to a peer | Two owners send the same case back and forth |

I implemented the first three designs and studied hierarchy and swarm as alternatives. For example, a regional outage could warrant a lead per region coordinating local compute and network specialists. Require each lead to return impacted services, evidence IDs and unresolved questions. In a swarm, an intake agent could transfer a failed checkout to payments, which could hand it to identity after finding a login failure. Only one agent needs to own that request at a time. OpenAI's [educational Swarm implementation](https://github.com/openai/swarm) illustrates transfer of control through handoffs.

## What the research suggests

[Anthropic's research system](https://www.anthropic.com/engineering/multi-agent-research-system) used a lead to split broad searches among workers. Separate context windows can help when one search would crowd out another. The team observed roughly 15 times the token use of ordinary chat for multi-agent work. That denominator matters when forecasting costs.

[Du et al.](https://arxiv.org/abs/2305.14325) studied agents exchanging and revising answers over multiple rounds. A critique is useful when a second perspective can reveal a specific error. This experiment uses a bounded variant with a separate judge and a single exchange.

[Kim et al.](https://arxiv.org/abs/2512.08296) reported gains on decomposable financial reasoning and losses on sequential planning. A useful test before adding workers is whether each can finish with a small, independent packet of evidence. If everyone must read every intermediate result, coordination may consume the expected gain.

## Experiment

I gave each approach the same list of monitoring signals and required it to return one of database, storage, memory, network or ask. It also produces a short summary and a trace. A shared lookup tool assigns a cause and strength from 1 to 3 to each recognized signal. Unknown signals contribute no points. A unique leader needs at least two points. Ties and insufficient support trigger a question.

1. **Single** sums every event, so repeated observations count independently.
2. **Supervisor** routes memory and storage to a resource specialist and database and network to a service specialist. Each counts identical signals once. The lead merges their reports. Idle workers are skipped. Execution is sequential.
3. **Debate** gives one advocate every event and the other distinct events. Each proposes a decision, then reports the score of its own proposal minus the rival's score under its own evidence policy. An abstention has zero score. The judge accepts agreement, otherwise selects the larger margin and escalates equal margins.
4. **Control** applies both policies in one agent. It compares the two proposals using their summed scores. This is algebraically equivalent to comparing the two margins and isolates the overhead of exchanging messages.

I defined [16 synthetic cases](incidents.json), including four where I expected the agent to ask for more information. For example, repeated packet loss in proxy represents distinct observations, while repeated pool timeouts in payments come from one noisy source. The agents cannot see that distinction. I used deterministic Python agents throughout, so I could test the routing and decision rules locally without production logs or paid model calls.

### Results per completion

| Approach | Exact decisions | Asked user | Mean turns | Mean wall µs | Mean CPU µs | Estimated CPU USD |
|---|---:|---:|---:|---:|---:|---:|
| Single | 13/16 (81.25%) | 4 | 1.00 | 4.23 | 4.19 | 5.83e-11 |
| Supervisor | 13/16 (81.25%) | 5 | 3.06 | 10.74 | 10.63 | 1.48e-10 |
| Debate | 14/16 (87.50%) | 4 | 5.00 | 16.04 | 15.87 | 2.20e-10 |
| Control | 14/16 (87.50%) | 4 | 1.00 | 7.62 | 7.49 | 1.04e-10 |

[Raw results and examples](results.json) come from Python 3.12.16 on Linux. After one untimed pass, I ran each approach for 15 batches of 200 calls per case, or 48,000 timed completions. Order rotated by case and repetition. The wall clock includes lookup, scoring, message recording and summary generation. It excludes loading and writing files. A turn means one trace entry. Repeating deterministic inputs reduces timing noise but leaves only 16 quality observations.

I measured quality by exact agreement with the expected decision, including correct escalations. It does not measure prose quality. API cost was $0 per completion. CPU cost uses measured process seconds per completion multiplied by an illustrative $0.05 per CPU-hour and divided by 3,600. This excludes idle capacity, memory and billing minimums. These are local estimates, unsuitable for predicting hosted model latency or spend.

### Where the decisions changed

| Case | Expected | Single | Supervisor | Debate and control |
|---|---|---|---|---|
| payments | network | database | network | ask |
| ingest | memory | ask | memory | memory |
| batch | ask | database | database | database |
| proxy | network | network | ask | network |
| backup | storage | storage | ask | storage |

When I compared the traces, I found that all the errors came from five incidents. On ingest, three failed writes tied one strong memory signal. Counting distinct messages broke that tie. On payments, the frequency view favored database 6 to 4 and the distinct view favored network 4 to 2. Neither margin won. On batch, every approach trusted a slow query despite unrelated weak symptoms. My next step would be to capture timestamps and monitor IDs so the system can distinguish retries from independent observations.

## Operating limits

- **Cost explosion.** Four workers over three rounds can generate twelve worker calls before planning, retries or judging. Budget total calls, elapsed time and spend per request. For hosted models, sum input and output token charges and tool fees across every attempt, then divide by completed jobs. Track failures separately.
- **Context sharing.** Give workers a task ID, scoped signals and a return schema. Keep raw logs in one access-controlled store. Pass evidence references and uncertainty to the lead. The demo filters worker inputs in memory and records score summaries.
- **Loop detection.** The demo stops on a repeated role, action and payload within a session or an attempted seventh turn. Its fixed routes also bound debate to one exchange. For dynamic handoffs, normalize state, count hops and stop on repeated routes without new evidence.
- **When to ask the user.** Escalate when evidence is missing, competing explanations tie or the budget expires. Ask for an independent signal, such as a connection count from the affected interval. In production, pause before an unapproved change. This demo cannot modify a service.

## When not to go multi-agent

I would keep a single owner for short lookups, tightly ordered changes, strict latency targets or tasks where all agents would consult identical evidence. Here the apparent 6.25 percentage point improvement over the first baseline disappeared against the stronger control. One additional correct case provides little evidence of general superiority.

For this task, I would choose the single-agent control. It matched debate on every decision and took less than half the time. Before deploying a team, I would compare it against a tool-equipped single agent with the same information and budget on unseen incidents. I would track incorrect confident answers, unnecessary escalations, tail latency and cost per resolved incident. I would only add workers if independent investigations improved those outcomes enough to justify the overhead.
