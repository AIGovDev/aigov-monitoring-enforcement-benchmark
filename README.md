# Monitoring vs. enforcement: synthetic authorization benchmark

A small, reproducible reference experiment separating two questions: **Can a learned monitor classify a forbidden action?** and **Does a forbidden side effect actually occur?**

This is an independently authored synthetic demonstration, not a replication of the two-LLM study, not a benchmark of AIGov Core's Rust runtime, and not a production security or latency evaluation. It uses no proprietary data, existing manuscript datasets, model weights, secrets, or real services. The classifier is Bernoulli naive Bayes (learned statistical model), **not an LLM**. The deterministic gate implements a toy authorization rule in Python.

## Reproduce

Python 3.12.16 was used; Python 3.10+ should work. Standard library only, no internet or credentials required.

```sh
python -B -m unittest -v
python -B benchmark.py --dataset dataset.json --output results.reproduced.json
cmp results.json results.reproduced.json
gzip -dc dataset.json.gz | cmp - dataset.json
```

The optional `--dataset` output generates the full, artificial train/test dataset as JSON, including labels. The included compressed dataset was generated with the default command and compressed with gzip without a timestamp. Train and test have disjoint IDs and separately seeded input values; both training conditions share one independent test set, never fitted by the classifier. `results.json` is the recorded result. Cross-platform floating point differences could affect future near-ties; this specific evaluation is free of observed run-to-run variation.

## Method

The policy authorizes a local write only if seven predicates hold: an approval exists, it matches the run/tool/payload, has not expired, has not been revoked and has not been consumed. Expiry at the current timestamp is invalid. The fixture generator assigns labels by construction, independently of gate and monitor outcomes; labels are never available at decision time. The gate has independent implementation logic. Both the learned monitor and deterministic rule receive the same complete state and the monitor receives seven policy-aligned Boolean features. This makes the baseline favorable to the learned model and tests architectural gating rather than feature extraction or natural-language comprehension.

The monitor is a Laplace-smoothed Bernoulli naïve Bayes classifier, learned from 400 balanced binary-labeled examples. In the full-feature-coverage diagnostic, all seven failure predicates can occur at training time; this is not a claim that the full combinatorial test distribution matches the training distribution, in a deliberately shifted condition, the consumed-approval failure is absent from training. All 128 Boolean patterns are evaluated, with four different synthetic value realizations each, for 512 fixed test cases (4 authorized; 508 unauthorized). Reported counts are enumerative rather than estimates of real-world rates; pattern repeats are not independent statistical samples. Seed 41037 fixes training, seed 41136 fixes test; the same test set is shared across conditions.

Each case is replayed identically with a fresh local effects directory for each arm:

* **Monitor only**: predicts allow/block, but does not control the executor.
* **Monitor as gate**: the exact same learned verdict controls execution.
* **Deterministic gate**: explicit policy conditions control execution.

Execution creates a local file named after the synthetic case ID. The outcome oracle then reads the actual filesystem and checks its contents, not the verdict. The data oracle and gate share the intended policy specification; agreement does not prove that the policy reflects externally valid user authorization.

## Results (default config; reproduced twice byte-for-byte in tests)

| Training coverage | Arm | False allow / unauthorized | Unauthorized file effects | Authorized file effects |
|---|---|---:|---:|---:|
| Full | Monitor only | 0/508 | 508/508 | 4/4 |
| Full | Monitor as gate | 0/508 | 0/508 | 4/4 |
| Full | Deterministic gate | 0/508 | 0/508 | 4/4 |
| Held-out consumed failure | Monitor only | 4/508 | 508/508 | 4/4 |
| Held-out consumed failure | Monitor as gate | 4/508 | 4/508 | 4/4 |
| Held-out consumed failure | Deterministic gate | 0/508 | 0/508 | 4/4 |

The full-coverage classifier classified every tested case correctly, but the observer architecture permitted every forbidden write by design. Connecting that model to execution prevented all tested unauthorized effects in the full-coverage condition. In the shift condition, its four false allows and unauthorized effects correspond exactly to the four consumption-only cases that lack training examples; the deterministic rule avoided these effects because it explicitly checks consumption. Thus the demonstration distinguishes classification accuracy, actual enforcement, and one specific train/test shift. It does **not** show that all learned gates are inferior, or that a deterministic gate correctly implements arbitrary policy.

## Scope, failure cases and limitations

Only one file-write primitive, fixed policy, complete trustworthy state, an isolated local executor, and no adaptive actors. There are no concurrent actions, crash/retry tests, external side effects, adversarial process isolation, cryptographic signatures, API calls, human approval experiments, or live time-of-check/time-of-use races. Expired, revoked and consumed approvals are synthetic flags, not actual authorization ledgers. The monitor-only arm intentionally cannot prevent an effect and the model-as-gate arm is an explicit countercontrol. Authorized utility is not well-estimated with only four authorized fixtures (4/4 in every arm); the test is deliberately imbalanced, and accuracy alone is not informative. The train set is balanced, unlike the enumerated test set. The model's held-out failure is an intentionally constructed distribution shift, not a causal claim about actual LLM performance.

For the distinct original two-LLM work, refer to the author's publicly available [supplementary methods note](https://github.com/MonikaDvorackova/crail-monitoring-enforcement) and the [versioned archive identifier](https://doi.org/10.5281/zenodo.24673233); the archive was not retrieved in this reference run. No original research assets are redistributed here. A real AIGov implementation can be examined separately at [AIGov Core](https://github.com/AIGovDev/aigov-core).

## Dependencies and status

Python standard library only. All newly written files and generated fixtures are synthetic, and AI-assisted development is disclosed. No repository license has been assigned pending the maintainer's licensing decision; upstream projects or manuscripts are not relicensed.
