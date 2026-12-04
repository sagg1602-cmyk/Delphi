# Retrieval Recall@5 over the 25 fixture notes

> **Agent-run evidence.** This report was produced by the backend agent, not by a
> teammate. It does not stand in for Xitlaly's own confirmation of #26.

| | |
|---|---|
| Date (UTC) | 2026-12-04 |
| Code commit | `aaa747b` (branch `agent/backend`) |
| Fixture revision | `3a14b9d`, the last commit that touched `backend/test_data/notes/` (25 notes) |
| Database | a disposable `_test` PostgreSQL database; the check runs in a transaction and rolls back |
| Retrieval code changed | No. `app/services/memory/retrieval.py` is untouched by this task |

## Command

```bash
cd backend && source .venv/bin/activate
python -m app.services.memory.recall_check --fixtures      # the 16 scenarios below
python -m app.services.memory.recall_check                 # the original 10-scenario mode, still works
```

`--fixtures` reads `TEST_DATABASE_URL` only and refuses a database whose name does not end
in `_test`. It applies the Alembic migration, loads all 25 notes through `create_note` for one
check user, keeps a fixture-id to database-id map, scores the scenarios, and rolls back.

## Result

**Recall@5 = 16/16 = 1.00 (fixtures 3a14b9d)**

A scenario is a HIT when every expected note id is in the top 5. The one query with no
matching note is a HIT only when the result is `[]`. Expected ids are fixture ids (line 2 of
each note file) and were written down in `recall_check.py` before the first run. They were not
changed after seeing a result.

| Result | Query | Expected | Top 5 |
|---|---|---|---|
| HIT | `Photosynthesis Calvin cycle chloroplasts` | [1] | [1] |
| HIT | `Binary search sorted list` | [3] | [3] |
| HIT | `French Revolution Bastille Reign of Terror` | [4] | [4, 17] |
| HIT | `thylakoids stroma chlorophyll` | [1] | [1] |
| HIT | `electronegativity fluorine atomic radius` | [9] | [9] |
| HIT | `categorical imperative duty` | [21] | [21] |
| HIT | `conditioned stimulus unconditioned response` | [11, 12] | [11, 12] |
| HIT | `Pavlov bell dogs salivated` | [12] | [12] |
| HIT | `washers dryers quarters detergent` | [25] | [25] |
| HIT | `practice sorted list algorithms computer science` | [3] | [3] |
| HIT | `stats homework residuals data science` | [7] | [7] |
| HIT | `physics quiz force mass acceleration` | [5] | [5] |
| HIT | `heart ventricles atria valves` | [23] | [23] |
| HIT | `Marbury Madison judicial review Supreme Court` | [19] | [19] |
| HIT | `preterite imperfect Spanish past tense` | [22] | [22, 10] |
| HIT | `quantum chromodynamics gluon confinement` | [] | [] |

Scenario mix: 3 title matches, 3 body-only matches, 1 near-duplicate pair (Classical
Conditioning 11 and Pavlov's Dogs 12), 1 query for the deliberately unrelated note (Dorm
Laundry Schedule, 25), 3 task-style queries built with `build_task_query`, 4 other single-topic
lookups (one of them, `Pavlov bell dogs salivated`, separates the two near-duplicate notes),
and 1 no-match query. The harness can report a miss: with two deliberately wrong
expectations added in a scratch run, it printed 2 `MISS` lines and `16/18 = 0.89`. Two runs of
the real scenarios gave identical output.

## Misses

None in this run. That is a statement about these 16 queries, not a claim that retrieval is
good in general.

## How much this number means

- **The scenarios are easy.** Most queries use distinctive words that appear in one note
  (`thylakoids`, `categorical imperative`, `Marbury`). A score of 1.00 on queries like these is
  close to a ceiling. It would not catch a retrieval change that only hurts vague or
  paraphrased queries.
- **Recall@5 does not measure precision.** Several hits also returned unrelated notes in the top 5,
  for example `French Revolution Bastille Reign of Terror` also returned note 17 (Impressionism;
  its text contains "French") and `preterite imperfect Spanish past tense` also returned note 10
  (Plate Tectonics; its text contains "past"). The original mode shows the same pattern: `Econ
  problem set on equilibrium price` returned notes 2, 4, 21 and 24, which probably came from the
  generic words "problem set" (not confirmed by inspecting the ranking). Extra notes like these
  could show up as weak evidence on a card. TASK-012 covers the task-title case.
- **Small sample.** N = 16 over 25 notes, written by the same agent that ran them. It is a
  regression guard and a sanity check, not an evaluation.

## Other T4 clauses: existing tests

These are cited, not duplicated. They run in the normal suite (`cd backend && pytest`):

- Two users with overlapping keywords see only their own notes: `tests/test_retrieval.py::test_other_user_never_sees_alex_notes`
- A deleted note is absent from search: `tests/test_retrieval.py::test_deleted_note_disappears`
- A stopword-only query returns `[]`: `tests/test_retrieval.py::test_only_stopwords_returns_empty_list`

## Raw output

```text
fixture id -> database id: {1: 7, 2: 8, 3: 9, 4: 10, 5: 11, 6: 12, 7: 13, 8: 14, 9: 15, 10: 16, 11: 17, 12: 18, 13: 19, 14: 20, 15: 21, 16: 22, 17: 23, 18: 24, 19: 25, 20: 26, 21: 27, 22: 28, 23: 29, 24: 30, 25: 31}
  HIT   'Photosynthesis Calvin cycle chloroplasts'  expected [1]  top-5 [1]
  HIT   'Binary search sorted list'  expected [3]  top-5 [3]
  HIT   'French Revolution Bastille Reign of Terror'  expected [4]  top-5 [4, 17]
  HIT   'thylakoids stroma chlorophyll'  expected [1]  top-5 [1]
  HIT   'electronegativity fluorine atomic radius'  expected [9]  top-5 [9]
  HIT   'categorical imperative duty'  expected [21]  top-5 [21]
  HIT   'conditioned stimulus unconditioned response'  expected [11, 12]  top-5 [11, 12]
  HIT   'Pavlov bell dogs salivated'  expected [12]  top-5 [12]
  HIT   'washers dryers quarters detergent'  expected [25]  top-5 [25]
  HIT   'practice sorted list algorithms computer science'  expected [3]  top-5 [3]
  HIT   'stats homework residuals data science'  expected [7]  top-5 [7]
  HIT   'physics quiz force mass acceleration'  expected [5]  top-5 [5]
  HIT   'heart ventricles atria valves'  expected [23]  top-5 [23]
  HIT   'Marbury Madison judicial review Supreme Court'  expected [19]  top-5 [19]
  HIT   'preterite imperfect Spanish past tense'  expected [22]  top-5 [22, 10]
  HIT   'quantum chromodynamics gluon confinement'  expected []  top-5 []
Recall@5 = 16/16 = 1.00 (fixtures 3a14b9d)
```
