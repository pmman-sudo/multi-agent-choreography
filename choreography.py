"""Read-only incident triage using deterministic agents and a local runbook."""
from collections import Counter
from dataclasses import dataclass, field

# Entries encode a possible cause and diagnostic strength, never a case ID.
RUNBOOK = {
    "pool timeout": ("database", 2),
    "connections full": ("database", 3),
    "slow query": ("database", 2),
    "no space": ("storage", 3),
    "writes failed": ("storage", 1),
    "dns failure": ("network", 3),
    "packet loss": ("network", 1),
    "resolver timeout": ("network", 2),
    "oom killed": ("memory", 3),
    "memory high": ("memory", 1),
}
PATTERNS = ("single", "supervisor", "debate", "control")


class StopRun(Exception):
    pass


@dataclass
class Session:
    limit: int = 6
    trace: list = field(default_factory=list)
    seen: set = field(default_factory=set)

    def send(self, role, action, payload):
        key = (role, action, repr(payload))
        if key in self.seen:
            raise StopRun("repeated state")
        if len(self.trace) >= self.limit:
            raise StopRun("turn budget exhausted")
        self.seen.add(key)
        self.trace.append(dict(role=role, action=action, data=payload))


def lookup(events):
    return [(event, *RUNBOOK[event]) for event in events if event in RUNBOOK]


def scores(rows):
    totals = Counter()
    for _, cause, weight in rows:
        totals[cause] += weight
    return totals


def choose(totals):
    best = max(totals.values(), default=0)
    leaders = [cause for cause, value in totals.items() if value == best]
    return leaders[0] if best >= 2 and len(leaders) == 1 else "ask"


@dataclass(frozen=True)
class Specialist:
    name: str
    domains: tuple

    def inspect(self, session, rows):
        evidence = [row for row in rows if row[1] in self.domains]
        report = scores(dict.fromkeys(evidence))
        session.send(self.name, "report distinct signals", dict(report))
        return report


def supervise(session, rows):
    workers = [Specialist("resources", ("memory", "storage")),
               Specialist("services", ("network", "database"))]
    session.send("supervisor", "delegate", {w.name: w.domains for w in workers})
    combined = Counter()
    for worker in workers:
        scoped = [row for row in rows if row[1] in worker.domains]
        if scoped:
            combined.update(worker.inspect(session, scoped))
    session.send("supervisor", "merge", dict(combined))
    return choose(combined)


@dataclass
class Advocate:
    name: str
    evidence: list
    proposal: str = ""

    def propose(self, session):
        totals = scores(self.evidence)
        self.proposal = choose(totals)
        session.send(self.name, "propose", dict(pick=self.proposal, scores=dict(totals)))

    def critique(self, session, rival):
        totals = scores(self.evidence)
        margin = totals[self.proposal] - totals[rival.proposal]
        session.send(self.name, "challenge", dict(opponent=rival.proposal,
                     alternative=self.proposal, margin=margin))
        return margin


def debate(session, rows):
    frequency = Advocate("frequency", rows)
    diversity = Advocate("diversity", list(dict.fromkeys(rows)))
    frequency.propose(session)
    diversity.propose(session)
    a = frequency.critique(session, diversity)
    b = diversity.critique(session, frequency)
    # Equal weight to both views. A tied disagreement needs a human.
    if frequency.proposal == diversity.proposal:
        winner = frequency.proposal
    elif a == b:
        winner = "ask"
    else:
        winner = frequency.proposal if a > b else diversity.proposal
    session.send("judge", "verdict", dict(pick=winner, margins=[a, b]))
    return winner


def run(pattern, events, limit=6):
    session = Session(limit)
    rows = lookup(events)
    reason = "weak or conflicting evidence"
    try:
        if pattern == "single":
            totals = scores(rows)
            session.send("generalist", "rank", dict(totals))
            result = choose(totals)
        elif pattern == "control":
            # One agent can apply the same two views without messaging.
            raw, unique = scores(rows), scores(dict.fromkeys(rows))
            x, y = choose(raw), choose(unique)
            combined = raw + unique
            result = x if x == y or combined[x] > combined[y] else (
                y if combined[y] > combined[x] else "ask")
            session.send("generalist", "compare both views", dict(pick=result))
        elif pattern == "supervisor":
            result = supervise(session, rows)
        elif pattern == "debate":
            result = debate(session, rows)
        else:
            raise ValueError(pattern)
    except StopRun as error:
        result, reason = "ask", str(error)
    evidence = sorted({event for event, cause, _ in rows if cause == result})
    summary = (f"Likely {result} issue based on {', '.join(evidence)}."
               if result != "ask" else
               f"Escalate ({reason}). Can you provide an independent metric or log?")
    return dict(pick=result, summary=summary, trace=session.trace, lookups=len(events))
