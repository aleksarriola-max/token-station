# What does Relate add?

All three offline methods made the same decisions on this benchmark. The
difference is what a reviewer can inspect after closing and reopening the
database. The crew reuses the graph to turn missing evidence into work and
preserve the reasons and records behind its decisions.

| Result | Flat retrieval | Read-only Relate Cypher | Offline crew |
|---|---:|---:|---:|
| Exact decision, value and reason | 23/23 | 23/23 | 23/23 |
| Correct answers to answerable cases | 10/10 | 10/10 | 10/10 |
| Justified unknowns | 13/13 | 13/13 | 13/13 |
| False certainty | 0 | 0 | 0 |
| Unnecessary unknowns | 0 | 0 | 0 |
| Exact dated evidence sets | 23/23 | 23/23 | 23/23 |
| Cases with an inspectable native evidence witness | 0 | 14 | 14 |
| Findings or claims connected to a Run and brief after reopen | 0 | 0 | 22 |
| Unknown-node refusal backed by a saved Run | 0 | 0 | 1 |
| Missing provider decisions backed by an open research task | 0 | 0 | 5 |

## Run it

From the repository root, with `graph/requirements.txt` installed:

```sh
python graph/crew/benchmark.py --reports reports/relate-benchmark
```

The command writes `benchmark.json` with every question, expected outcome,
dated evidence, each method's result, native witness rows and the crew's
record IDs. It also saves `crew.rl` so those IDs are queryable. The command
checks the two Relate arms against the raw-file answer key, verifies the
crew's persisted lineage and leaves the source store unchanged.

## Comparison setup

- **Same questions.** All arms receive the same 23 prompts and typed
  selectors. The prompts cover confirmed, tentative, conflicting and missing
  providers, fund-to-asset-to-obligor exposure, and three views of BNY Mellon
  custody. A balance, a different fund's relationship or a provider in a
  different role cannot substitute for a matching dependency.
- **Same scope.** The cutoff is December 9, 2026. The answer key reads the
  D1 seed and migrations, curated provider file, unaggregated BENJI positions
  and December 9 AUM snapshot. It sums, filters and checks those inputs
  independently of the three arms. The answers do not use later review
  decisions from the separate BENJI and OUSG evidence demos. Input and graph
  file hashes are in the report.
- **Flat retrieval.** The control exhaustively filters structured source
  records by exact metadata. It sums raw positions, joins custody records to
  AUM by fund ID and returns dated source references. It has no graph and no
  top-K truncation.
- **Read-only Cypher.** This arm reads and verifies typed Relate relationships,
  matches source dates and uses the same decision and formatting rules as
  the flat control. Its witness rows identify the actual source and path
  endpoints, including asset IDs for positions.
- **Offline crew.** Ingestor checks the snapshot. Auditor creates Findings and
  Tasks, Sweeper writes and ranks dependency Findings, and Scenario writes
  Claims or records a refusal. Briefer links the records it used. The
  benchmark reads those persisted records from a reopened file. Some
  supporting source rows are also retrieved by the same read-only queries.

An exact decision matches the status, value and reason. Exact dated evidence
matches the full expected set of source URL, date and relationship scope,
including an empty set for gaps. A native witness requires one or more
returned graph or source rows. A persisted abstention may instead have an
open research task or a recorded Scenario refusal. The refusal is a measured
outcome distinct from a benchmark execution error.

## Inspect three cases

- **BENJI → Credit Agricole CIB SA.** All arms calculate **$150,000,000**
  from the published positions. Cypher shows the dated asset paths. The
  crew's saved Scenario claim appears in a Briefer run.
- **USYC custody.** All arms say **unknown for confirmed custody**. The
  reported custody relationship is tentative. Across the dated AUM
  snapshot, treating it as tentative produces **66.6% observed BNY Mellon
  custody share** and a **35.5% confirmed-only lower bound**.
- **OUSG custody.** All arms return **unknown** for the missing role.
  The crew also leaves an open research task linked to its Auditor finding.

This is a small fixed benchmark with repeated views of the same evidence.
It measures evidence handling under explicit selectors on one offline
snapshot. Free-form routing, model accuracy, and live discovery require
separate evaluations.
