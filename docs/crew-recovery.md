# Resume an interrupted Auditor task

Run the offline demo on macOS or Linux with the repository’s Relate dependency
installed. Use a new reports directory.

```sh
python graph/crew/recovery.py demo --reports reports/crew-recovery
```

The supervisor copies the committed database, starts an Auditor worker and
forces an abrupt process exit after the worker commits BENJI’s missing-auditor
Finding. The interruption happens before the worker links the follow-up research
task or finishes the Run. The supervisor reads the saved audit Task ID from
Relate and passes it to a fresh worker. That worker reads the fund, role and
prior Run from the database. The prior checkpoint stays available for inspection.

| Relate record | After the interruption | After resume |
|---|---|---|
| Audit Task | Claimed by attempt 1 | Done after attempt 2 |
| First Run | Running at `finding_written` | Interrupted, with its checkpoint retained |
| Second Run | Absent | Successful, linked to the first with `RESUMES` |
| Missing-auditor Finding | One open Finding | Same Finding ID and first-seen time, linked to both Runs |
| Research follow-up | The stopped attempt created no follow-up | One open task for the missing evidence |

The restart checks the provider relationship again before using the same Finding
key as the regular Auditor. The evidence gap remains **unknown**. The Auditor
completes the audit Task and leaves the research Task open. A repeat resume
leaves the recorded state unchanged. The demo also verifies the source
database’s hash.

The output includes `recovery.rl` and `recovery.json` with the before and after
states, attempt IDs and follow-up ID. To inspect the final history directly,
substitute the audit Task ID from the receipt into this read-only Cypher query:

```cypher
MATCH (t:Task {id:$task})-[:TRACKS]->(f:Finding)-[:PRODUCED_BY]->(r:Run)-[:ATTEMPTED]->(t)
RETURN t.status AS task, f.id AS finding, f.status AS findingStatus,
       r.attempt AS attempt, r.outcome AS outcome, r.checkpoint AS checkpoint
ORDER BY attempt
```

The recovery command uses an operating-system file lock for local workers.
The test covers a process exit after a durable checkpoint and a restart on
the same machine. The graph stores the work state and history.
