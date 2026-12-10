# Token Station’s two-minute judge demo

Open the downloaded ZIP, extract it, and open `index.html`. Select **Start
timed demo** to advance through four scenes in **1 minute 49 seconds**, or
use **Next** to present at your own pace. `walkthrough.md` contains the
matching narration. Open proof links after the timed walkthrough if you want
to stay within the recording window.

| Time | Show |
|---|---|
| 0:00–0:32 | BENJI’s wrong-role rejection, approved auditor and simulated withdrawal |
| 0:32–0:56 | The accuracy tie and the evidence Relate preserves after reopening |
| 0:56–1:19 | Two Auditor attempts and one current Finding after recovery |
| 1:19–1:49 | The exact cash-leg crossover and the unknown all-in switch cost |

## Rebuild with Relate

From a clean, committed checkout with `graph/requirements.txt` installed:

```sh
python graph/crew/judge_demo.py reports/token-station-judge-demo.zip
```

The builder exercises all four offline commands, preserves their JSON receipts
and Relate databases, and binds them to the same seed store and Git revision.
The included manifest lists each file’s hash. The extracted browser walkthrough
uses the recorded outputs and works without a server, network connection, or
API key. The Relate databases within the ZIP can also be reopened independently.

GitHub Actions builds the ZIP as `token-station-judge-demo`. The other artifacts
from the workflow contain the individual demos.
[Evidence workflow](https://github.com/aleksarriola-max/token-station/actions/workflows/evidence-impact.yml)
