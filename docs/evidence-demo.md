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

## Live issuer verification

With `curl` available, install the optional PDF parser and replay the handoff
against the issuer's annual report:

    python -m pip install pypdf
    python graph/crew/research_demo.py --live-source --reports reports/live-demo --approve

The verifier fetches the supported issuer PDF, locates the signed opinion for
BENJI's March 2026 fiscal period, and prints the page and document hash. The
demo reads the actual signer from that page. The model has no authority to
choose a different fetch domain or promote a fact.

For agent-led discovery, install `anthropic`, set `ANTHROPIC_API_KEY`, and use
`--discover` instead of `--live-source`. Anthropic can search the SEC and
Franklin Templeton domains. The demonstration can verify the BENJI annual report or the OUSG Form ADV and stops if search finds no supported result. `--model` instead uses
Anthropic to propose from the supplied evidence. The no-key online verifier
was tested. The keyed paths still need an end-to-end run.

## Second investigation and evidence view

    python graph/crew/research_demo.py --fund ousg --live-source --reports reports/ousg --approve

The OUSG demo uses the adviser’s Form ADV for Ondo I LP. It reads the
named auditor from Schedule D and keeps custody unknown because the auditor
evidence cannot resolve the custody task. Both demo commands generate
`evidence.html` in their reports directory. Open it to inspect the Finding,
Task, Proposal, source, and Run, plus the reviewer’s approval or rejection
reason. Live runs include the document hash with the promoted evidence.

## Keep and reopen the evidence graph

    python graph/crew/research_demo.py --fund ousg --approve --reports reports/ousg --save-graph reports/ousg/ousg.rl
    python graph/crew/evidence_view.py reports/ousg/ousg.rl --fund ousg --reports reports/reopened

The saved database contains the decision trail, including the rejected
wrong-role proposal, the approved proposal, and the open custody task. The
second command recreates the view directly from a copy of the saved database.
It works without an API key or a network connection.

## Build the BENJI release

From a clean, committed checkout with Relate installed:

    python graph/crew/benji_release.py reports/token-station-benji.zip

Extract the ZIP and open `index.html`. The release contains the approved graph,
a separate graph after a simulated withdrawal, both HTML decision views,
before/after briefs, and the machine-readable impact comparison. The simulation
removes the specific dated BENJI auditor binding on a copy and reopens the
research task. The historical proposal stays in Relate. The issuer’s evidence
has not been withdrawn.

The build reopens both databases, checks the watched answers, and reproduces
both HTML views byte for byte. `manifest.json` names the source revision and
Relate version and lists the SHA-256 of each file. GitHub Actions builds the
same package and runs the crew tests on a second checkout after the full crew
has written to its store.

## Two-minute recording

Open the [judge walkthrough](../JUDGE.md) in one tab and the terminal in
another. Stage the OUSG command with a new reports directory. Use the same
case from start to finish.

| Time | Show | Say |
|---|---|---|
| 0:00–0:18 | OUSG before-review column | “This fund is missing an auditor and a custodian in our risk graph. We found a primary source. What does it actually let us change?” |
| 0:18–0:52 | Run the OUSG replay and show the wrong-role rejection | “The filing names an auditor. The verifier rejects it as custody evidence. All watched graph results stay the same.” |
| 0:52–1:25 | Show the approved result and the linked filing | “With reviewer approval, Relate records BPM LLP for Ondo I LP as of the filing date. The next audit closes that finding. Custody stays unknown and the BNY Mellon claim stays fresh.” |
| 1:25–1:48 | Open the saved graph's evidence view | “Each decision links to its task, source and run. The same offline replay works for BENJI, using a different primary document.” |
| 1:48–1:58 | Show the published judge walkthrough and CI | “Both cases are reproducible from the repo. CI checks the before-and-after results and regenerates the evidence views from the saved databases.” |

The default replay uses reviewed evidence and deterministic verification.
Use the separately verified live-source command if you want to show document
retrieval. Keep each source date visible on screen.
