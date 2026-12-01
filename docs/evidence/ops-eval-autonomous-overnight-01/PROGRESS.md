# OpsPilot overnight progress

## 2026-12-02 — Baseline and Context handoff

- Development Base `b03f400bd3a7fcbe59e6110839f640899a531007`, Runtime `a0321d568033b0dfdcc40e527d743a698e418761`, remote main `60eee87bfe3cca522011316cb4cd2c0064ad291b`. Branch `codex/ops-eval-autonomous-overnight-01`.
- Read target governance, Skill, frozen Context contract, historic outcomes, M2 gates and open-source reference. North Star Blob `43dabda468506717c6956e676dfad4304c4f38e6`, AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`, Skill `d405c8d413d633824b279202cc1503dab4cf0b03`.
- P0-A already delivered on the continuation sibling. Verified remote and fast-forwarded this evidence branch to `7123c7c82cbc11a19046f3c38dfd6ea87b1b0ba5` from the requested Base. This preserves the four reviewed answer bindings, all history and the original continuation hashes. The continuation must execute only at `b70611151f3cc7da4cb615f1837554f7c5d2f220`; this aggregate branch cannot substitute for that execution commit. See [review](../ops-eval-04-a-continuation/MAIN_AGENT_CONTEXT_REVIEW.json) and [readiness](../ops-eval-04-a-continuation/SEND_READINESS.json).
- Real Context continuation remains NOT_RUN. The available external authority matches only the stopped original Campaign and SHA. Original Claim exists, continuation Claim absent. Do not retry either path under the current authority.
- Goal for the offline work is to distinguish losses before the model, losses in model generation, and losses after generation, then measure personal recall at the actual SDK boundary while holding other inputs constant. User-facing behavior of the production Runtime stays pinned.
- Resume next from P0-B replay and P0-C Memory audit, then freeze P0-D before execution, finish P1-A wire proof and safety checks, P1-B calibration, P1-C report and P2 interview assets. AR-04B stays HOLD / UNVERIFIED. No new Provider request or production write.

## Context failure replay (P0-B)

- Main Agent has issued ACCEPT_WITH_LIMITS for the continuation Execution SHA. Real continuation remains NOT_RUN for lack of new authorization and exact-SHA readiness.
- Ran `python docs/evidence/ops-eval-autonomous-overnight-01/replay_context.py --out ../context-replay-01.json` with the existing Python network fence. Exit 0. Both reconstructed historical parent summaries exactly match the actual second dispatch. B1 six contract variants and B3 actual wire checked.
- Next freeze Personal Memory design and test a small official-Grant SDK pair. Actual Personal Memory selection ignores the query and assembles a bounded profile. Recall OFF can also hide dependent same-session summaries/answers, so use fresh sessions with empty history.

## Personal Memory formal Runtime Mock (P0-C/D and P1-A)

- Source audit and three paired cases frozen in commits 822872f2 and cd8ca00e before dispatch. M1 and M2 each select one current record ON. M3 selects one related and two unrelated profile records. OFF exposes none. Each recorded ON/OFF pair produced the same SDK input after normalizing fresh IDs and removing the memory block. Six isolated runs, one synthetic SDK request each, no production write, USD 0. Real semantics NOT_RUN.
- Two targeted pytest invocations passed 6/6 and 1/1, including old-summary/answer reassembly after recall OFF. See MEMORY_OFFLINE_REPORT.md for commands, raw requests, evidence hashes and proposal. This does not change AR-04B HOLD / UNVERIFIED.
- Next close the authorized Context continuation with its raw evidence, then finish the historical calibration, cross-experiment report and interview preparation.

## Authorized Context continuation and failure calibration (P0-A and P1-B)

- New authorization and independent readiness matched the published digests. Exact b7061115 once, new external output, claim preserved. One real Q2-HYBRID SUMMARY, then CONTEXT_SUMMARY_ITEM_INVALID, 3 NOT_RUN, no retries. Original Claim retained. Archive remotely verified at f58ad487 and merged only into this evidence candidate. The original program scoring and past packs remain intact. See ../ops-eval-04-a-continuation/live-01/REPORT.md.
- Historical Provider replay verified 28 files, two review bindings and 10/10 controls. New failure-specific decision evidence 11/11. Kept first utility import failure. See FAILURE_TAXONOMY.md.
- No further Context paid action. Next compile the cross-campaign denominators and interview knowledge asset, and document Memory's zero-fee readiness boundaries.

## Cross-campaign synthesis (P1-C)

- SYNTHESIS.md reports separate Fixture, SDK Mock, live business and Context evidence and aligns both original/new Context campaign rows without pooling denominators.
- MEMORY_ADMISSION_DRAFT.md and MEMORY_BUDGET_PROPOSAL.json document the smallest follow-on entry scope, peak ceiling USD 0.028974 and current NOT_RUN. No actual Memory send or live execution SHA.
- Next finish the interview asset and final integrity/remote checks.

## Closed implementation candidate (P2)

- INTERVIEW_NOTES.md is anchored to commit 8f2e4b7e. MORNING_REPORT.md links all requested outputs and the final candidate branch. The candidate commit itself provides the exact final HEAD.
- Context continuation remote verified at f58ad487; one SUMMARY, app USD 0.002077, estimate USD 0.000229212, invoice unverified. Do not retry either Context Campaign. The original and continuation Claim remain unchanged.
- True Memory, D/F, holdout and full product reruns remain NOT_RUN. AR-04B stays HOLD / UNVERIFIED. Future work requires independent review and a separate Memory decision, not a third Context batch.
