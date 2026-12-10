# Demo the evidence handoff

From the repository root, with Relate installed:

    python graph/crew/research_demo.py --reports reports/evidence-demo --approve
    python graph/eval.py

The demo makes a temporary copy of `data/tokenstation.rl`. The Auditor finds that
BENJI has no auditor edge and opens a Task. The Researcher reads it from Relate,
then stores a Proposal using a reviewed SEC filing. The verifier rejects using
this evidence for the custodian role. The explicit approval flag allows the
separate promotion step to record the auditor for the period ended March 31,
2026. Rerunning the Auditor resolves the missing-edge finding. The CLI displays
the relationship and links it to the filing through the Proposal. Review the
before and after reports to see which finding disappeared.

The replay uses the structured evidence in `data/research/`. It records the
source URL, document location, publication date, and fiscal period. The
historical finding establishes who audited that period. Continuing appointment
is unknown. The demo leaves the checked-in graph unchanged.

To use Anthropic for evidence selection, install `anthropic`, set
`ANTHROPIC_API_KEY` and add `--model`. The model receives the task and reviewed
evidence candidates. Code checks the proposed fund, role and exact reviewed
record before promotion. The live model path requires a key. Open-web discovery
and live source validation are separate from this curated replay.

## Two-minute recording

- **0:00–0:20** Ask what a BNY Mellon outage could touch. Show observed and
  confirmed-only exposure and the unknowns.
- **0:20–0:45** Show the BENJI evidence gap and the Task created by the Auditor.
- **0:45–1:25** Run the evidence demo. Point to the wrong-role rejection, the
  Researcher's proposal, and the reviewer-approved graph relationship.
- **1:25–1:45** Show the resolved finding in the before/after trace and the
  SEC source. Mention the March 31 fiscal period.
- **1:45–2:00** Show the offline replay and golden evaluation commands.
