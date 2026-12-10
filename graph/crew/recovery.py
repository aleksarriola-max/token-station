"""Run or resume a queued provider audit. The demo stops a worker after its finding commits."""
import argparse
from contextlib import closing, contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfileobj
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import relate

from graph.crew.auditor import provider_gaps, write_provider_gap
from graph.crew.common import digest, finish_run, start_run, timestamp
from graph.crew.researcher import ROLES, enqueue

STOPPED_AT_CHECKPOINT = 75


@contextmanager
def transaction(g):
    g.begin_transaction()
    try:
        yield
        g.commit_transaction()
    except BaseException:
        if g.transaction_active():
            g.rollback_transaction()
        raise


def enqueue_audit(g, fund: str, role: str) -> str:
    if role not in ROLES:
        raise ValueError("unknown provider role")
    params = {"id": digest(["provider_audit", fund, role]), "fund": fund,
              "role": role, "now": timestamp()}
    rows = g.execute(
        "MATCH (f:Fund {id:$fund}) MERGE (t:Task {id:$id}) "
        "ON CREATE SET t.kind='provider_audit', t.role=$role, t.status='open', "
        "t.createdAt=$now, t.attempts=0 "
        "MERGE (t)-[:ABOUT]->(f) RETURN t.id AS task", params,
    ).data
    if not rows:
        raise ValueError("fund is not in the graph")
    return rows[0]["task"]


def claim(g, task: str, resume: bool) -> tuple[dict, str | None]:
    with transaction(g):
        rows = g.execute(
            "MATCH (t:Task {id:$task, kind:'provider_audit'})-[:ABOUT]->(f:Fund) "
            "RETURN f.id AS fund, t.role AS role, t.status AS status, t.attempts AS attempts, "
            "t.currentRun AS previous", {"task": task},
        ).data
        if len(rows) != 1:
            raise ValueError("queued provider audit not found")
        [item] = rows
        if item["status"] == "done":
            return item, None
        previous = item["previous"]
        if item["status"] == "claimed":
            if not resume:
                raise ValueError("this task requires explicit resume")
            finish_run(g, previous, "interrupted")
        elif item["status"] != "open":
            raise ValueError("the audit task cannot be claimed")
        run = start_run(g, "Auditor", {"task": task, "fund": item["fund"], "role": item["role"]})
        g.execute(
            "MATCH (t:Task {id:$task}), (r:Run {id:$run}) "
            "SET t.status='claimed', t.currentRun=$run, t.attempts=$attempt, "
            "r.attempt=$attempt, r.checkpoint='claimed' MERGE (r)-[:ATTEMPTED]->(t)",
            {"task": task, "run": run, "attempt": item["attempts"] + 1},
        )
        if previous:
            g.execute("MATCH (r:Run {id:$run}), (p:Run {id:$previous}) MERGE (r)-[:RESUMES]->(p)",
                      {"run": run, "previous": previous})
        return item, run


def worker(database: Path, *, task: str | None = None, fund: str = "", role: str = "",
           stop: bool = False) -> str:
    path = database.resolve(strict=True)
    # All recovery workers take this lock before opening the embedded writer. The
    # operating system releases it on worker exit, including an abrupt stop.
    with path.with_suffix(path.suffix + ".worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(relate.Database(str(path))) as g:
            resume = task is not None
            task = task if resume else enqueue_audit(g, fund, role)
            item, run = claim(g, task, resume)
            if run is None:
                return task
            fund, role = item["fund"], item["role"]
            params = {"task": task, "run": run, "fund": fund, "role": role}
            with transaction(g):
                finding = None
                if provider_gaps(g, role, fund):
                    finding = write_provider_gap(g, run, fund, role)
                    g.execute(
                        "MATCH (t:Task {id:$task}), (f:Finding {id:$finding}), (r:Run {id:$run}) "
                        "MERGE (t)-[:TRACKS]->(f) SET r.checkpoint='finding_written'",
                        {**params, "finding": finding},
                    )
                else:
                    g.execute(
                        "MATCH (f:Finding {kind:'orphan',subjectId:$fund,field:$role}) "
                        "WHERE f.status <> 'resolved' SET f.status='resolved', f.resolvedAt=$now",
                        {**params, "now": timestamp()},
                    )
            if stop:
                if finding is None:
                    raise ValueError("the simulation requires a missing provider relationship")
                g.flush()
                print(f"Stopping after Finding write for audit task {task}", flush=True)
                # An abrupt process exit bypasses context cleanup and leaves the Run in flight.
                os._exit(STOPPED_AT_CHECKPOINT)
            with transaction(g):
                if finding is not None:
                    enqueue(g, run, finding)
                finish_run(g, run)
                g.execute(
                    "MATCH (t:Task {id:$task, currentRun:$run}), (r:Run {id:$run}) "
                    "SET t.status='done', t.closedAt=$now, r.checkpoint='complete'",
                    {**params, "now": timestamp()},
                )
            return task


def readback(database: Path) -> dict:
    with closing(relate.Database(str(database), read_only=True)) as g:
        [task] = g.execute(
            "MATCH (t:Task {kind:'provider_audit'})-[:ABOUT]->(:Fund {id:'benji'}) "
            "WHERE t.role='auditor' RETURN t.id AS id, t.status AS status, t.attempts AS attempts, "
            "t.currentRun AS current_run"
        ).data
        params = {"task": task["id"]}
        attempts = g.execute(
            "MATCH (r:Run)-[:ATTEMPTED]->(:Task {id:$task}) "
            "OPTIONAL MATCH (r)-[:RESUMES]->(p:Run) "
            "RETURN r.id AS id, r.outcome AS outcome, r.attempt AS attempt, r.checkpoint AS checkpoint, "
            "r.inputHash AS input_hash, p.id AS resumes ORDER BY attempt", params,
        ).data
        findings = g.execute(
            "MATCH (f:Finding {kind:'orphan', subjectId:'benji', field:'auditor'}) "
            "RETURN f.id AS id, f.status AS status, f.firstSeen AS first_seen, f.lastSeen AS last_seen, f.text AS text"
        ).data
        producers = g.execute(
            "MATCH (:Task {id:$task})-[:TRACKS]->(:Finding)-[:PRODUCED_BY]->(r:Run)"
            "-[:ATTEMPTED]->(:Task {id:$task}) RETURN r.id AS id ORDER BY r.attempt", params,
        ).data
        followups = g.execute(
            "MATCH (:Task {id:$task})-[:TRACKS]->(:Finding)<-[:RESOLVES]-(t:Task) "
            "RETURN t.id AS id, t.status AS status", params,
        ).data
        research_producers = g.execute(
            "MATCH (:Task {id:$task})-[:TRACKS]->(:Finding)<-[:RESOLVES]-(:Task)"
            "-[:PRODUCED_BY]->(r:Run)-[:ATTEMPTED]->(:Task {id:$task}) "
            "RETURN r.id AS id ORDER BY r.attempt", params,
        ).data
        return {"task": task, "attempts": attempts, "findings": findings,
                "producing_runs": [r["id"] for r in producers], "research_tasks": followups,
                "research_producing_runs": [r["id"] for r in research_producers]}


def demo(reports: Path) -> dict:
    source = ROOT / "data/tokenstation.rl"
    original = sha256(source.read_bytes()).hexdigest()
    reports.mkdir(parents=True, exist_ok=True)
    database = reports / "recovery.rl"
    with source.open("rb") as src, database.open("xb") as dst:
        copyfileobj(src, dst)
    command = [sys.executable, __file__, "--database", str(database)]
    failed = subprocess.run([*command, "work", "--fund", "benji", "--role", "auditor", "--simulate-stop"],
                            capture_output=True, text=True, check=False, timeout=30)
    if failed.returncode != STOPPED_AT_CHECKPOINT:
        raise RuntimeError(f"worker did not stop at the expected checkpoint: {failed.stderr}")
    stopped = readback(database)
    if (stopped["task"]["status"] != "claimed" or len(stopped["attempts"]) != 1
            or stopped["attempts"][0]["outcome"] != "running"
            or stopped["attempts"][0]["checkpoint"] != "finding_written"
            or len(stopped["findings"]) != 1 or stopped["research_producing_runs"]):
        raise RuntimeError("the interruption did not leave the expected durable checkpoint")
    resume = [*command, "resume", stopped["task"]["id"]]
    subprocess.run(resume, check=True, capture_output=True, text=True, timeout=30)
    recovered = readback(database)
    first, second = recovered["attempts"]
    [finding] = recovered["findings"]
    if (recovered["task"]["status"] != "done" or recovered["task"]["attempts"] != 2
            or recovered["task"]["current_run"] != second["id"]
            or [first["outcome"], second["outcome"]] != ["interrupted", "success"]
            or second["resumes"] != first["id"] or second["input_hash"] != first["input_hash"]
            or recovered["producing_runs"] != [first["id"], second["id"]]
            or finding["id"] != stopped["findings"][0]["id"]
            or finding["first_seen"] != stopped["findings"][0]["first_seen"]
            or finding["last_seen"] <= stopped["findings"][0]["last_seen"] or finding["status"] != "open"
            or recovered["research_producing_runs"] != [second["id"]]
            or recovered["research_tasks"] != [{"id": finding["id"], "status": "open"}]):
        raise RuntimeError("recovery did not preserve one Finding and both attempts")
    subprocess.run(resume, check=True, capture_output=True, text=True, timeout=30)
    if readback(database) != recovered or sha256(source.read_bytes()).hexdigest() != original:
        raise RuntimeError("a repeat resume changed the result or the original store")
    result = {"stopped_worker_exit_code": failed.returncode, "after_stop": stopped,
              "after_resume": recovered, "repeat_resume_unchanged": True, "seed_sha256": original}
    (reports / "recovery.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("work")
    init.add_argument("--fund", required=True)
    init.add_argument("--role", required=True, choices=ROLES)
    init.add_argument("--simulate-stop", action="store_true")
    retry = commands.add_parser("resume")
    retry.add_argument("task", help="Audit Task ID. Fund, role and attempt state are read from Relate.")
    run_demo = commands.add_parser("demo")
    run_demo.add_argument("--reports", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "demo":
        recovered = demo(args.reports)["after_resume"]
        print(f"{len(recovered['attempts'])} attempts · {len(recovered['findings'])} current Finding · "
              f"{len(recovered['research_tasks'])} open research task")
    else:
        if args.database is None:
            parser.error("--database is required for work and resume")
        try:
            if args.command == "work":
                task = worker(args.database, fund=args.fund, role=args.role, stop=args.simulate_stop)
            else:
                task = worker(args.database, task=args.task)
            print(f"Audit task complete: {task}")
        except (ValueError, BlockingIOError) as error:
            parser.exit(1, f"Worker stopped: {error}\n")


if __name__ == "__main__":
    main()
