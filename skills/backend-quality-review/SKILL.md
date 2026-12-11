---
name: backend-quality-review
description: Review or harden the backend of an agentic product against evidence-backed release criteria. Use for backend quality audits, hackathon engineering reviews, or comparisons with reference projects such as Polyfork. Focus on executable artifacts, verification, state changes, recovery, and measured platform contribution.
---

# Backend quality review

Begin with a real user decision and the artifact that records its result. Trace it through capture, validation, approval, persistence, and external consumption. Inspect executable code, tests, and the deployed workflow before assigning maturity. Distinguish public implementation evidence from claims made about private components. When auditing Token Station, read `docs/backend-quality.md` from its checkout.

| Gate | Evidence to inspect |
| --- | --- |
| Source contract | Exact subject, role, observation time, source location, units, and coverage. Exercise wrong-subject and missing-data inputs. A missing value stays unknown; explicit zero is a separate case. |
| Proposals and approval | Follow data from an observation to a proposed state change. Check the human decision or deterministic policy that authorizes mutation. Try repeat delivery and approval after the source changes. |
| Reproducible output | Recompute a versioned outcome from a clean store and pinned inputs. Compare the applied rules, evidence and revisions. Use at least one internally coherent modified export to distinguish a consistency check from reference verification. |
| Recovery | Trace source failure and recovery, corrections for the same cutoff, duplicates, and selective recomputation. Check what users see during failure and which prior facts remain available. |
| Platform contribution | Measure the relevant behavior against a named baseline with equivalent inputs and work. Keep validation accuracy, affected work, latency, and deployment status distinct. Label synthetic cases and disclose test-set size. |
| Automatic learning | Turn a demonstrated failure into a scoped regression test. Require a reviewable change before the system applies a new production rule. |

Deliver a prioritized ledger of verified, partial, missing, or unverified gates. Each entry names the evidence, the consequence for the user, and the acceptance test for the next improvement. If implementation is requested, start with the gap that most affects correctness or completes a broken user flow. Verify the original entry point after the change and report local, CI, and deployed results separately.

Polyfork is a reference for separating generation, independent measurement, judgment, and publication. Its [public API](https://polyfork.dev/api) and [catalog index](https://github.com/lucas-martinic/polyfork-catalog) expose output contracts. Use the [author's submission](https://devpost.com/software/polyfork) for the reported factory workflow. Treat revenue and presentation rules as requirements only where the target competition calls for them.
