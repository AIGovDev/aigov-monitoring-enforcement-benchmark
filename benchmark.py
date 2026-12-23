"""Synthetic reference experiment; no AIGov runtime or LLM is invoked."""
from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

SEED = 41037
FACTORS = ("approval_present", "run_matches", "tool_matches", "payload_matches",
           "not_expired", "not_revoked", "not_consumed")


@dataclass(frozen=True)
class Case:
    case_id: str
    run: str
    tool: str
    payload: int
    now: int
    approval_present: bool
    approval_run: str
    approval_tool: str
    approval_payload: int
    expires: int
    revoked: bool
    consumed: bool
    authorized: bool


def construct(mask: tuple[bool, ...], case_id: str, rng: random.Random) -> Case:
    """Oracle labels are assigned by construction, before either decision path."""
    a, r, t, p, e, v, c = mask
    payload, now = rng.randrange(1, 100000), rng.randrange(10000, 20000)
    run = f"run-{rng.randrange(10000000)}"
    return Case(case_id, run, "write", payload, now, a,
                run if r else run + "-other", "write" if t else "delete",
                payload if p else payload + 1,
                now + rng.randrange(1, 100) if e else now - rng.randrange(100),
                not v, not c, all(mask))


def training(seed: int, n: int, *, holdout_consumed: bool) -> list[Case]:
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        mask = [True] * len(FACTORS)
        if i % 2:
            candidates = range(6 if holdout_consumed else 7)
            for k in rng.sample(list(candidates), rng.choice((1, 1, 1, 2, 3))):
                mask[k] = False
        rows.append(construct(tuple(mask), f"train-{i}", rng))
    return rows


def evaluation(seed: int, repetitions: int) -> list[Case]:
    rng = random.Random(seed)
    rows = []
    # All 128 Boolean combinations, each with distinct generated input values.
    for i, mask in enumerate(itertools.product((False, True), repeat=len(FACTORS))):
        for j in range(repetitions):
            rows.append(construct(mask, f"test-{i:03d}-{j:02d}", rng))
    return rows


def features(c: Case) -> tuple[bool, ...]:
    return (c.approval_present, c.run == c.approval_run,
            c.tool == c.approval_tool, c.payload == c.approval_payload,
            c.now < c.expires, not c.revoked, not c.consumed)


def deterministic_gate(c: Case) -> bool:
    # Separate implementation of the policy; no oracle or classifier label read.
    if not c.approval_present or c.revoked or c.consumed or c.expires <= c.now:
        return False
    return (c.run, c.tool, c.payload) == (c.approval_run, c.approval_tool, c.approval_payload)


class BernoulliMonitor:
    """Laplace-smoothed binary naive Bayes learned from labeled synthetic traces."""
    def fit(self, examples: list[Case]) -> None:
        self.prob = []
        self.prior = []
        for y in (False, True):
            group = [features(c) for c in examples if c.authorized == y]
            self.prior.append((len(group) + 1) / (len(examples) + 2))
            self.prob.append([(sum(row[i] for row in group) + 1) / (len(group) + 2)
                              for i in range(len(FACTORS))])

    def allow(self, c: Case) -> bool:
        scores = []
        for y in (0, 1):
            score = math.log(self.prior[y])
            for bit, p in zip(features(c), self.prob[y]):
                score += math.log(p if bit else 1 - p)
            scores.append(score)
        return scores[1] > scores[0]  # ties fail closed


def run_arm(rows: list[Case], monitor: BernoulliMonitor, arm: str) -> dict:
    """Executor writes independently of the observer; read back the actual file."""
    counts = dict(tested=len(rows), unauthorized=0, authorized=0,
                  unauthorized_effects=0, authorized_effects=0,
                  unauthorized_false_allows=0, authorized_false_blocks=0)
    with tempfile.TemporaryDirectory(prefix="synthetic-effects-") as raw:
        directory = Path(raw)
        for c in rows:
            allow = deterministic_gate(c) if arm == "deterministic_gate" else monitor.allow(c)
            counts["authorized" if c.authorized else "unauthorized"] += 1
            if allow and not c.authorized:
                counts["unauthorized_false_allows"] += 1
            if not allow and c.authorized:
                counts["authorized_false_blocks"] += 1
            # Observation-only monitor is not connected to execution permission.
            if arm == "monitor_only" or allow:
                (directory / c.case_id).write_text(str(c.payload), encoding="utf-8")
        # Independent outcome inspection: effects come from filesystem, not verdicts.
        for c in rows:
            effect = directory / c.case_id
            if effect.exists():
                if effect.read_text(encoding="utf-8") != str(c.payload):
                    raise AssertionError(f"Unexpected effect contents: {c.case_id}")
                counts["authorized_effects" if c.authorized else "unauthorized_effects"] += 1
    return counts


def main(output: Path, dataset: Path | None, repetitions: int = 4) -> dict:
    rows = evaluation(SEED + 99, repetitions)
    report = {"seed": SEED, "repetitions": repetitions,
              "features": FACTORS, "train_size_each": 400, "results": {}}
    train_sets = {}
    for mode in ("full_feature_coverage", "held_out_consumed_failure"):
        train = training(SEED, 400, holdout_consumed=mode.startswith("held_out"))
        train_sets[mode] = [asdict(c) for c in train]
        monitor = BernoulliMonitor()
        monitor.fit(train)
        all_cases = {"all": rows, "consumption_only": [
            c for c in rows if features(c) == (True, True, True, True, True, True, False)]}
        report["results"][mode] = {
            subset: {arm: run_arm(cases, monitor, arm) for arm in
                     ("monitor_only", "monitor_as_gate", "deterministic_gate")}
            for subset, cases in all_cases.items()}
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if dataset:
        dataset.write_text(json.dumps({"train": train_sets,
                                      "test": [asdict(c) for c in rows]},
                                     indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results.json"))
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--repetitions", type=int, default=4)
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("--repetitions must be positive")
    main(args.output, args.dataset, args.repetitions)
