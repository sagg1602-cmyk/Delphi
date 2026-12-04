# Delphi API (dev only)

One place for the contract and how to run it. There is no login. Send `X-Dev-User: dev-user-1`, or send no header and the API uses `dev-user-1`. JSON `user_id` stays an integer. `dev-user-1` is user id `1`.

The live docs are at http://localhost:8000/docs while the server is running, and the live schema is http://localhost:8000/openapi.json. Those are current. `swagger.html` in this folder is the saved Week 1 page and is stale: it does not list the newer routes (search and recommendations). Do not use it.

A route is the web address. JSON is the text format of the data. snake_case means names like `due_date`.

## What we agree on

A saved note:

`{"id":1,"user_id":1,"title":"Binary search trees","content":"Left < parent < right.","source_type":"manual","source_path":"notes/binary-search.md","created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}`

A saved task:

`{"id":1,"user_id":1,"title":"Finish problem set 4","due_date":"2026-10-30","status":"todo","duration_minutes":90,"priority":"high","created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}`

A saved interest:

`{"id":1,"user_id":1,"name":"python","active":true,"created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}`

`created_at` and `updated_at` are equal until an edit. Timestamps are ISO 8601 in UTC. The date field on a task is `due_date`. Marking a task completed sends `"status": "done"`.

| What we agree on | What it means | Delphi, as built |
| --- | --- | --- |
| The path (URL) | The web address of the resource | `/health`, `/notes`, `/notes/{id}`, `/notes/search`, `/notes/import`, `/notes/import/zip`, `/graph`, `/discover`, `/tasks`, `/tasks/{id}`, `/interests`, `/interests/{id}`, `/recommendations/generate`. No `/api/v1`. Local address: http://localhost:8000. |
| The HTTP method | The action | GET fetches, POST creates, PATCH changes, DELETE removes. |
| The request body | Data sent to the server | Names use snake_case. Do not send `id` or `user_id`. A PATCH sends only the fields to change. |
| The response body | Data the server sends back | Creating and updating return the whole saved item. Lists are plain arrays, newest first. No wrapper object. |
| Error handling | What a failure looks like | 422 means the data was invalid. 404 `{"detail": "Note not found"}` is a missing note or someone else's note. Tasks and interests use the same shape. An unknown `X-Dev-User` is 404 `{"detail": "User not found"}`. A repeated interest name for the same user is 409. 503 `{"detail": "Database unavailable"}` means the database is unreachable (`GET /health` is the one exception: it answers 503 `{"status": "error", "database": "unreachable"}`). 503 `{"detail": "Recommendation catalog unavailable: <path>: <problem>"}` is `POST /recommendations/generate` when `shared/fixtures/resources.json` is missing, is not valid JSON, or has an invalid entry. The message names the file and the problem, and there is no fallback list. |
| Authentication | How we know who is calling | Header `X-Dev-User`. This is a local development header, not login. A missing header means `dev-user-1`. `get_current_user_id` in `app/api/deps.py` is the only function a later authentication change replaces. |

**Who needs what.** Xitlaly and Youssef: import from `app.repositories` while the working directory is `backend/`. The function list and columns are in [app/repositories/SCHEMA.md](app/repositories/SCHEMA.md). Youssef's active rows are `list_active_tasks` (`status` is `todo`) and `list_active_interests` (`active` is true). `GET /tasks` still returns done tasks. Miya: the examples below, and the browser rule: the API allows only the origins in `CORS_ALLOW_ORIGINS` (default `http://localhost:3000`; see Configuration). `allow_headers` is `*`, so the browser may send `X-Dev-User`. Maddie: `POST /notes` accepts `title`, `content`, `source_type`, and `source_path`. Do not send the file's line-2 id. The server assigns `id`. `source_path` is the file path, and it can be omitted.

## Repository functions

Plain synchronous functions. `db` is an open SQLAlchemy connection. The caller commits.

```python
list_active_tasks(db, user_id)
list_active_interests(db, user_id)
list_notes(db, user_id)
get_note(db, user_id, note_id)
create_note(db, user_id, title, content, source_type, source_path)
```

`get_note` returns `None` when the id is missing or belongs to another user.

## Prerequisites

- Python 3.11 or newer (3.13 works)
- PostgreSQL 14 or newer, or Docker

PostgreSQL is the team's database. This app does not run on anything else.

### Option A: Docker

```bash
docker run --name delphi-pg -e POSTGRES_USER=delphi -e POSTGRES_PASSWORD=delphi_dev \
  -e POSTGRES_DB=delphi -p 5432:5432 -d postgres:16
docker exec delphi-pg createdb -U delphi delphi_test
```

If the container already exists, start it with `docker start delphi-pg`.

### Option B: native install (macOS/Linux)

```bash
createuser --pwprompt delphi   # use password: delphi_dev
createdb -O delphi delphi
createdb -O delphi delphi_test
```

`delphi_dev` is a local placeholder password, not a production secret.

### If this database already has Week 1 tables

`alembic upgrade head` creates tables. It does not change a database that already has Week 1's `users`, `notes`, or `tasks`, and it does not delete rows. On that database the upgrade stops because the relation already exists, and the existing rows stay where they are.

Point `DATABASE_URL` at a new empty database, created with `createdb`, and run the upgrade there. Do that when the old database has notes or tasks you still need.

Pytest drops tables only for the database named by `TEST_DATABASE_URL`, and only after checking that the name ends in `_test`. That drop is not a setup step for `delphi`.

## Configuration

From `backend/`:

```bash
cp .env.example .env
```

| Variable | What it does |
| --- | --- |
| `DATABASE_URL` | Connection string for the development database `delphi`. Alembic, the API, and `python -m app.seed` read this. |
| `TEST_DATABASE_URL` | Connection string for `delphi_test`. Pytest reads this and refuses to run if the database name does not end in `_test`. Tests never read `DATABASE_URL`. |
| `CORS_ALLOW_ORIGINS` | Browser origins allowed to call the API, comma-separated exact origins such as `http://localhost:3000,http://localhost:3002`. Default when unset or blank: `http://localhost:3000`. `*` is refused: the API will not start and the error names this variable. Restart uvicorn after changing it. |

## Install and run

Run every command from `backend/`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
uvicorn main:app --reload --port 8000
```

`alembic upgrade head` creates the tables. It does not delete data. `python database.py` runs that same upgrade. The API does not migrate on startup. `python -m app.seed` ensures `dev-user-1` and empty `dev-user-2`, then inserts sample tasks and interests if those titles and names are not already there. The task due dates are two and five days after the seed run. It does not insert notes. Running the seed again does not add a second copy and does not change a due date already stored. Then open http://localhost:8000/docs.

The only migration in this change is `0001_initial` in `backend/alembic/versions/`. One migration per pull request, and only Ava edits that directory.

## Example requests

### GET /health

```bash
curl -s -w "\nHTTP %{http_code}\n" http://localhost:8000/health
```

```text
{"status":"ok","database":"ok"}
HTTP 200
```

### POST /notes

```bash
curl -s -w "\nHTTP %{http_code}\n" -H "Content-Type: application/json" \
  -d '{"title":"Binary search trees","content":"Left < parent < right.","source_type":"manual","source_path":"notes/binary-search.md"}' \
  http://localhost:8000/notes
```

```text
{"id":1,"user_id":1,"title":"Binary search trees","content":"Left < parent < right.","source_type":"manual","source_path":"notes/binary-search.md","created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}
HTTP 201
```

Omit `source_path` and the saved value is null. Omit `source_type` and it is `manual`.

### GET /notes

```bash
curl -s -w "\nHTTP %{http_code}\n" http://localhost:8000/notes
```

```text
[{"id":1,"user_id":1,"title":"Binary search trees","content":"Left < parent < right.","source_type":"manual","source_path":"notes/binary-search.md","created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}]
HTTP 200
```

### GET /notes/{id}

```bash
curl -s -w "\nHTTP %{http_code}\n" http://localhost:8000/notes/1
```

```text
{"id":1,"user_id":1,"title":"Binary search trees","content":"Left < parent < right.","source_type":"manual","source_path":"notes/binary-search.md","created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}
HTTP 200
```

A missing id, or another user's id, is `{"detail":"Note not found"}` with HTTP 404.

### DELETE /notes/{id}

```bash
curl -s -w "\nHTTP %{http_code}\n" -X DELETE http://localhost:8000/notes/1
```

```text

HTTP 204
```

The body is empty. The row is removed. A missing id is HTTP 404 `{"detail":"Note not found"}`.

### POST /tasks

```bash
curl -s -w "\nHTTP %{http_code}\n" -H "Content-Type: application/json" \
  -d '{"title":"Finish problem set 4","due_date":"2026-10-30","status":"todo","duration_minutes":90,"priority":"high"}' \
  http://localhost:8000/tasks
```

```text
{"id":1,"user_id":1,"title":"Finish problem set 4","due_date":"2026-10-30","status":"todo","duration_minutes":90,"priority":"high","created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}
HTTP 201
```

`duration_minutes` and `priority` can be omitted. They are stored as null. `priority` is `low`, `medium`, or `high`.

### GET /tasks

```bash
curl -s -w "\nHTTP %{http_code}\n" http://localhost:8000/tasks
```

```text
[{"id":1,"user_id":1,"title":"Finish problem set 4","due_date":"2026-10-30","status":"todo","duration_minutes":90,"priority":"high","created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}]
HTTP 200
```

This list includes `done` tasks. `list_active_tasks` is the repository function that returns only `todo`.

### PATCH /tasks/{id}

```bash
curl -s -w "\nHTTP %{http_code}\n" -X PATCH -H "Content-Type: application/json" \
  -d '{"status":"done"}' \
  http://localhost:8000/tasks/1
```

```text
{"id":1,"user_id":1,"title":"Finish problem set 4","due_date":"2026-10-30","status":"done","duration_minutes":90,"priority":"high","created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:05:00.000000Z"}
HTTP 200
```

Send only the fields to change: `title`, `status`, `due_date`, `duration_minutes`, `priority`. `"due_date": null` clears the date. The same null clears `duration_minutes` and `priority`. `title` and `status` cannot be null. `updated_at` changes. A missing task is HTTP 404 `{"detail":"Task not found"}`.

### POST /interests

```bash
curl -s -w "\nHTTP %{http_code}\n" -H "Content-Type: application/json" \
  -d '{"name":"python"}' \
  http://localhost:8000/interests
```

```text
{"id":1,"user_id":1,"name":"python","active":true,"created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}
HTTP 201
```

The same user and the same name again is HTTP 409 `{"detail":"Interest already exists"}`.

### GET /interests

```bash
curl -s -w "\nHTTP %{http_code}\n" http://localhost:8000/interests
```

```text
[{"id":1,"user_id":1,"name":"python","active":true,"created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:00:00.000000Z"}]
HTTP 200
```

Inactive interests stay in this list. `list_active_interests` is the repository function that returns only `active` rows.

### PATCH /interests/{id}

```bash
curl -s -w "\nHTTP %{http_code}\n" -X PATCH -H "Content-Type: application/json" \
  -d '{"active":false}' \
  http://localhost:8000/interests/1
```

```text
{"id":1,"user_id":1,"name":"python","active":false,"created_at":"2026-11-06T08:00:00.000000Z","updated_at":"2026-11-06T08:05:00.000000Z"}
HTTP 200
```

Send `active` true to turn it back on. A missing interest is HTTP 404 `{"detail":"Interest not found"}`.

### GET /notes/search

```bash
curl -s -w "\nHTTP %{http_code}\n" "http://localhost:8000/notes/search?q=binary%20search&limit=2"
```

```text
[{"note_id":3,"user_id":1,"title":"Binary Search","excerpt":"Binary search finds a target in a sorted list by repeatedly halving the search range. Compare the middle element to the target, then discard the half that canno...","score":0.406,"source_type":"manual"}]
HTTP 200
```

`q` is the query (a stopword-only or empty query returns `[]`). `limit` is 1 to 20 and defaults to 5. Each result has `note_id`, `user_id`, `title`, `excerpt`, `score`, and `source_type`, and only the caller's notes are searched. The ids in this example and in the generate example below come from the fictional notes loaded with `load_notes`.

### POST /recommendations/generate

```bash
curl -s -w "\nHTTP %{http_code}\n" -X POST http://localhost:8000/recommendations/generate
```

```text
{"recommendations":[{"id":"study-1","type":"study","title":"Work on Practice binary search in Python","reason":"Practice binary search in Python is due in 2 day(s). Your note \"Binary Search\" shares topic keywords and may help you get started.","estimated_minutes":25,"evidence":[{"type":"task","id":1,"label":"Practice binary search in Python"},{"type":"note","id":3,"label":"Binary Search"}],"action":{"type":"open_task","target":1}},{"id":"discovery-res-16","type":"discovery","title":"Explore scikit-learn: Linear Models","reason":"This catalog resource matches your active interests: Python, data-science. It also shares topic keywords with \"Linear Regression\".","estimated_minutes":15,"evidence":[{"type":"interest","id":1,"label":"Python"},{"type":"interest","id":2,"label":"data-science"},{"type":"resource","id":"res-16","label":"scikit-learn: Linear Models"},{"type":"note","id":7,"label":"Linear Regression"}],"action":{"type":"open_url","target":"https://scikit-learn.org/stable/modules/linear_model.html"}}]}
HTTP 200
```

The body is `{"recommendations": [...]}` with at most two cards, built on request from the caller's saved rows and `shared/fixtures/resources.json`. Nothing is saved. `type` is `study` (action `open_task`, target is a task id) or `discovery` (action `open_url`, target is a catalog URL). Every `evidence` item (`task`, `note`, `interest`, `resource`) names a saved row or a catalog entry. Ids and wording depend on what is saved; this example is `dev-user-1` after `python -m app.seed` and `load_notes`. A user with no tasks or interests gets `{"recommendations":[]}`. A bad catalog is a 503 (see the error table).

### POST /notes/import

Save one Markdown file as a note for the caller. Multipart form field `file`, a `.md` or `.markdown` file of at most 1,000,000 bytes. The title is the first heading, or the file name without its extension if there is none. `source_type` is `markdown` and `source_path` is the original file name with any directory part dropped (both `/` and `\\`) and control characters removed. A file in the shared note layout (`# Title`, then a line with only the note id) loses the heading and the id line from `content`; plain Markdown needs no id and keeps its heading in `content`. Plain Markdown whose second line is only digits (for example a year) is read as the shared layout, and that line is dropped.

```bash
curl -s -w "\nHTTP %{http_code}\n" -F "file=@ml-basics.md;type=text/markdown" http://localhost:8000/notes/import
```

```text
{"id":26,"user_id":1,"title":"Gradient Descent","content":"# Gradient Descent\n\nWalk downhill on the loss surface.","source_type":"markdown","source_path":"ml-basics.md","created_at":"2026-12-04T08:02:11.774567Z","updated_at":"2026-12-04T08:02:11.774567Z"}
HTTP 201
```

Rejections, each `{"detail": ...}`:

| Status | Detail | When |
| --- | --- | --- |
| 415 | `File looks binary, upload a Markdown file` | The file contains a NUL byte, or its name does not end in `.md` or `.markdown` |
| 413 | `File is larger than 1 MB` | More than 1,000,000 bytes |
| 422 | `File is empty` | No bytes, or only whitespace, invisible characters (such as a non-breaking space) or byte-order marks |
| 422 | `File is not UTF-8 text` | The bytes are not valid UTF-8 |
| 422 | `<file name>: <field>: <message>` (a single string, unlike the list in Invalid input below) | A note over 50,000 characters, a title (first heading) over 200 characters, or a file name over 500 characters |

Notes are capped at 50,000 characters, so a file between about 50 KB and the 1 MB limit is a 422, not a 413. Uploading the same file twice saves two notes. A missing `file` field is also 422. The 1 MB check runs after the server has received the upload, so it limits what is stored, not what is sent; this is a local development API and must not be exposed. Every other route accepts JSON except `POST /notes/import/zip`, the other multipart route. It is registered before `/notes/{id}` so `import` is never read as an id.

### POST /notes/import/zip

Import the Markdown files in a ZIP export (multipart field `file`). Limits: upload 5,000,000 bytes, 20,000,000 bytes once decompressed, 200 entries, path depth 5. Only `.md` and `.markdown` entries become notes (`source_type` `markdown`, `source_path` the path inside the archive); other files, directories and macOS metadata (`__MACOSX/`, `._name`) are skipped. A title the user already has (ignoring case and extra spaces) is skipped, including a repeat inside the same archive. A bad Markdown entry (empty, binary, not UTF-8, over the note limits), an entry whose header says it is over 1,000,000 bytes (refused before it is decompressed), or an unreadable, corrupt or encrypted entry goes in `failed`; the rest still import. The response is always 200 for a readable archive, even when nothing was created.

```text
{"created":[{"id":27,"title":"Zip Week One","source_path":"course/week1.md"}],"skipped":[{"path":"course/diagram.png","reason":"Not a Markdown file"}],"failed":[{"path":"course/empty.md","reason":"File is empty"}]}
HTTP 200
```

The whole archive is refused, and nothing is imported, in these cases, each `{"detail": ...}`:

| Status | Detail | When |
| --- | --- | --- |
| 415 | `File is not a ZIP archive` / `ZIP archive is corrupt` | Not a ZIP, damaged, or its entry names cannot be read |
| 415 | `ZIP entry '<name>' is not allowed (absolute or parent-directory path)` | An absolute path, a drive-letter path such as `C:/x.md`, or `..` (with `/` or `\`) anywhere (a name like `Q: What is a limit.md` is fine) |
| 415 | `ZIP entry '<name>' is a symlink, which is not allowed` | Any symlink entry |
| 413 | `File is larger than 5 MB` | The upload is over 5,000,000 bytes |
| 413 | `ZIP has more than 200 entries` | More than 200 entries, directories included |
| 413 | `ZIP entry '<path>' is deeper than 5 levels` | A path of more than 5 parts |
| 413 | `ZIP expands to more than 20 MB` | The declared or actual decompressed size is over 20,000,000 bytes |

Entries are never extracted by name. Each is read into memory against a shared 20 MB budget, and the shared-layout parser briefly writes one entry at a time to a temporary file. The 5 MB check runs after the server has received the upload (see the single-file route).

### GET /graph

The caller's knowledge graph, built from existing rows: nodes are every note, every to-do task and every active interest; an edge joins two nodes that share keywords (the search stopwords apply, and task titles also drop the task filler words such as `problem` and `set`). `weight` is the Jaccard overlap of the two keyword sets (title and body for notes), edges under 0.1 are dropped, and each node keeps at most its 5 strongest edges. Nodes are sorted by `id`, edges by `weight` descending then `source` then `target`. Only the caller's rows appear; a user with none gets `{"nodes":[],"edges":[]}`.

```text
{"nodes":[{"id":"interest-1","type":"interest","ref_id":1,"label":"python"},{"id":"note-1","type":"note","ref_id":1,"label":"Binary Search"},{"id":"task-1","type":"task","ref_id":1,"label":"Practice binary search in Python"}],"edges":[{"source":"interest-1","target":"task-1","weight":0.333,"terms":["python"]},{"source":"note-1","target":"task-1","weight":0.25,"terms":["binary","search"]}]}
HTTP 200
```

The graph is built in memory on each request from an inverted index (only pairs that share a word are compared). It is quick at hundreds of notes (about 0.3 s for 500 dense notes) but grows with the square of heavily overlapping notes (about 2 s for 1,000 and 12 s for 2,000 dense synthetic notes); there is no cap on a user's notes yet.

Because Jaccard divides by all the words in both texts, long notes rarely reach 0.1: on the 25 fixture notes no two notes are linked. A change to the weight rule is proposed in the CONTRACT CHANGE REQUEST in `docs/handoffs/agent-backend.md` (TASK-022).

### GET /discover

Catalog resources ranked for the caller. `limit` is 1 to 100 and defaults to 20. A resource scores 1.0 for each active interest named in its `tags` plus 0.25 for each word shared by its title or description and the caller's note titles; scores are divided by the best score so the top result is `1.0`; resources that score 0 are left out; ties go to the lower resource id. `resource` is the catalog entry as it is in `shared/fixtures/resources.json`. A bad catalog is the same 503 as `POST /recommendations/generate`.

```text
[{"resource":{"id":"res-02","title":"bisect: Array bisection algorithm","url":"https://docs.python.org/3/library/bisect.html","description":"Standard-library module for binary search on sorted lists, with examples.","content_type":"documentation","estimated_minutes":15,"tags":["python","binary-search","algorithms","sorted-list"]},"matched_interests":["python"],"matched_terms":["binary","search"],"score":1.0}]
HTTP 200
```

### Invalid input (422)

A title that is empty after trimming is rejected. The message names the field. Sending `user_id` or `id` is also a 422.

```bash
curl -s -w "\nHTTP %{http_code}\n" -H "Content-Type: application/json" \
  -d '{"title":"   "}' http://localhost:8000/notes
```

```text
{"detail":[{"type":"string_too_short","loc":["body","title"],"msg":"String should have at least 1 character","input":"","ctx":{"min_length":1}}]}
HTTP 422
```

### Second user

`python -m app.seed` creates `dev-user-2` with no rows. The same calls with the header return empty lists.

```bash
curl -s -w "\nHTTP %{http_code}\n" -H "X-Dev-User: dev-user-2" http://localhost:8000/notes
```

```text
[]
HTTP 200
```

`GET /tasks` and `GET /interests` with that header are `[]` as well. `GET /notes/1` with that header is HTTP 404.

## Run the test

From `backend/`, with the virtualenv active and `delphi_test` created:

```bash
pytest
```

A bare `pytest` runs `test_main.py`, `tests/` and `test_recommendations_api.py` (the paths are set in `backend/pytest.ini`). It rebuilds `delphi_test` from the migration, then checks persistence, completion, deletion, interest deactivation, the second user, search, recommendations from saved rows, the catalog validator and its 503, CORS origins, the fictional notes, and health. `test_recommendations_api.py` does not use PostgreSQL. Pytest never connects to the `delphi` database.

The full MVP loop on the `_test` database (create, generate, complete, deactivate, delete, a second user, restart) is one test, also part of the run above:

```bash
pytest tests/test_live_smoke.py -v
```

The recommendation engine's unit tests import `backend.app`, so they run from the repository root, not from `backend/`:

```bash
backend/.venv/bin/python -m unittest backend.app.services.recommendations.test_engine
```


A pass looks like this:

```text
266 passed, 1 warning
```

The warning says Starlette would prefer the `httpx2` package. The tests use `httpx`, and they still pass.

## Demo script (about 3 minutes)

The seed already inserts tasks and interests, so the new task is not id 1. Use the ids printed by the create commands.

1. Start PostgreSQL (`docker start delphi-pg` if you used Option A).
2. From `backend/`, activate `.venv`. Run `alembic upgrade head`, then `python -m app.seed`, then `uvicorn main:app --reload --port 8000`.
3. In a second terminal, from `backend/`, create one note, one task, and one interest:

```bash
NOTE=$(curl -s -H "Content-Type: application/json" \
  -d '{"title":"Binary search trees","content":"Left < parent < right.","source_type":"manual","source_path":"notes/binary-search.md"}' \
  http://localhost:8000/notes)
TASK=$(curl -s -H "Content-Type: application/json" \
  -d '{"title":"Demo task","due_date":"2026-10-30","status":"todo"}' \
  http://localhost:8000/tasks)
INTEREST=$(curl -s -H "Content-Type: application/json" \
  -d '{"name":"astronomy"}' \
  http://localhost:8000/interests)
printf '%s\n' "$NOTE" "$TASK" "$INTEREST"
NOTE_ID=$(printf '%s' "$NOTE" | python3 -c "import json,sys; print(json.load(sys.stdin)['id'])")
TASK_ID=$(printf '%s' "$TASK" | python3 -c "import json,sys; print(json.load(sys.stdin)['id'])")
```

4. Mark that task completed and delete that note:

```bash
curl -s -H "Content-Type: application/json" -X PATCH \
  -d '{"status":"done"}' "http://localhost:8000/tasks/$TASK_ID"
echo
curl -s -o /dev/null -w "DELETE HTTP %{http_code}\n" -X DELETE \
  "http://localhost:8000/notes/$NOTE_ID"
```

The patch response has `"status":"done"` and a later `updated_at`. Delete prints `DELETE HTTP 204`.

5. Stop the server with Ctrl+C. Start it again with the same uvicorn command.
6. Show that the lists survived the restart:

```bash
curl -s "http://localhost:8000/notes/$NOTE_ID"
echo
curl -s http://localhost:8000/notes
echo
curl -s http://localhost:8000/tasks
echo
curl -s http://localhost:8000/interests
echo
```

The note request is `{"detail":"Note not found"}`. `GET /notes` no longer includes that note. `GET /tasks` still includes `Demo task` with `"status":"done"`, plus the seeded tasks `Practice binary search in Python` and `Review linear regression residuals`. `GET /interests` still includes `astronomy`, plus `Python` and `data-science` from the seed. A completed task remains in `GET /tasks` and is absent from `list_active_tasks`.

7. Show that the second user sees none of it:

```bash
curl -s -H "X-Dev-User: dev-user-2" http://localhost:8000/notes; echo
curl -s -H "X-Dev-User: dev-user-2" http://localhost:8000/tasks; echo
curl -s -H "X-Dev-User: dev-user-2" http://localhost:8000/interests; echo
```

Each body is `[]`.

## Schema

`users`: `id`, `external_id`, `name`, `created_at`. `external_id` is unique. The migration inserts `dev-user-1`. The seed inserts `dev-user-2` with no tasks, notes, or interests.

`notes`: `id`, `user_id`, `title`, `content`, `source_type`, `source_path`, `created_at`, `updated_at`. Index `idx_notes_user` on `user_id`. `source_path` is null when the client omits it.

`tasks`: `id`, `user_id`, `title`, `due_date`, `status`, `duration_minutes`, `priority`, `created_at`, `updated_at`. Index `idx_tasks_user` on `user_id`.

`interests`: `id`, `user_id`, `name`, `active`, `created_at`, `updated_at`. Unique on `(user_id, name)`. Index `idx_interests_user` on `user_id`.

`status` may be `todo` or `done`. That list lives in `TaskStatus` in `app/schemas/tasks.py`. `priority` may be `low`, `medium`, or `high`. There is no database CHECK, so adding a value later is a code change. On insert, `updated_at` equals `created_at`. Every update sets `updated_at = now()` in the SQL. There is no database trigger. Lists come back newest first (`created_at` descending, then `id` descending), as plain arrays, for the caller only.

## Where the code lives

- Routes: `backend/app/api/`
- The dev-user dependency: `backend/app/api/deps.py`
- Queries: `backend/app/repositories/`
- Request and response models: `backend/app/schemas/`
- Engine and Alembic helper: `backend/app/core/database.py`
- Seed: `backend/app/seed.py`
- `backend/main.py` and `backend/database.py` are the run commands and call those modules

CORS allows the origins in `CORS_ALLOW_ORIGINS` (default `http://localhost:3000`, read from `backend/.env` or the environment by `app/core/cors.py`). Allowed methods include GET, POST, PATCH, and DELETE. A value that is invalid, such as `*`, stops the API at startup with an error that names the variable.

`X-Dev-User` is a local development header, not login.

Search is `GET /notes/search`. It is registered before `GET /notes/{id}`. Each result has `note_id`, `user_id`, `title`, `excerpt`, `score`, and `source_type`.

`POST /recommendations/generate` reads the caller's saved tasks, interests, and notes, plus `shared/fixtures/resources.json`. It does not save recommendations and it does not substitute fixture tasks or notes. A completed task is left out of the study card. `dev-user-2` gets `{"recommendations":[]}`. `X-Dev-User` is still not login.

Also not built: login, recommendations stored in the database, notification tables, an `/api/v1` prefix, and custom error bodies beyond the status codes above.
