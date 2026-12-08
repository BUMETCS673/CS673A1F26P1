# Python API foundation

The backend uses Python 3.12, FastAPI for routes and request/response schemas,
and Uvicorn to run the application. nginx forwards local port 8080 to Uvicorn
on container port 8000. The folder keeps its historical movie-chatbot name;
new feature work targets event planning.

## Run with Docker

From the repository's `code` folder:

```bash
bash start_project.sh
```

This starts PostgreSQL first, which creates the shared `cs673_event_planning`
network, then the backend and frontend. It preserves existing database data.
Docker installs the Python dependencies; no local Python installation is needed.
For backend-only work, start the database before the backend:

```bash
docker compose --project-directory User_Database up -d --wait
docker compose --project-directory AI_Movie_Chatbot up -d --build --wait --wait-timeout 120
```

| URL | Response |
| --- | --- |
| http://localhost:8080/ | Original plain-text startup message |
| http://localhost:8080/api/health | HTTP 200 with `{"status":"ok"}` |
| http://localhost:3000/api/health/database | Vite → Python → PostgreSQL; HTTP 200 with `{"status":"ok","database":"ok"}` |
| http://localhost:8080/docs | Interactive Swagger API documentation |
| http://localhost:8080/redoc | Alternative API reference |
| http://localhost:8080/openapi.json | Generated OpenAPI schema |
| http://localhost:8080/does-not-exist | HTTP 404 with `{"detail":"Not Found"}` |

`/api/health` measures API liveness only. `/api/health/database` runs `SELECT 1`
using the reusable PostgreSQL helper; it returns HTTP 503 with a generic useful
message when configuration or the database is unavailable. It reads no user
records and returns no connection settings. Both endpoints also work through
nginx on port 8080. The interactive docs can call them through nginx.

The Docker development server reloads automatically after saving Python or JSON
files under `app/`. Keep the project running; refresh your browser or repeat
the API request to see the changed response. New files under `app/` are shared
with the container too. Source is mounted read-only; edit it on your computer.
Polling supports saves from Windows/WSL editors. Uvicorn's reload mode is enabled
by Compose for development; the Dockerfile's standalone command is unchanged.

After requirements, Docker, or environment changes, rerun `./start_project.sh`
to rebuild/recreate the apps. Database changes still need migrations. Inspect
reload/startup errors with:

```bash
docker compose --project-directory AI_Movie_Chatbot logs app web
```

Stop just the backend containers and network with:

```bash
docker compose --project-directory AI_Movie_Chatbot down
```

## Optional local Python workflow

From `AI_Movie_Chatbot`, with Python 3.12 installed:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# Match the default local Docker database. These are dummy development credentials.
export DB_HOST=127.0.0.1 DB_PORT=5432 DB_NAME=movie_users DB_USER=movie_admin
export DB_PASSWORD=local_dev_password
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Start PostgreSQL with the database-only Docker command above before using its
diagnostic endpoint. For Windows PowerShell, use `py -3.12 -m venv .venv`, activate
with `.venv\Scripts\Activate.ps1`, and set each variable with, for example,
`$env:DB_HOST = "127.0.0.1"`. Open http://localhost:8000/docs for this workflow.
Press Ctrl+C to stop. Run module commands from `AI_Movie_Chatbot` so Python can
find the `app` package.

## Where to add a feature

### Accounts: register, log in, log out

`app/routes/auth.py` defines the endpoints; `app/users.py` holds their SQL and
`app/passwords.py` hashes passwords with the standard library's scrypt (each
hash has its own salt; plain passwords are never stored).

| Endpoint | Result |
| --- | --- |
| `POST /api/auth/register` | 201 with the new user; 409 if the username or email exists (ignoring case); 422 for invalid fields |
| `POST /api/auth/login` | 200 with the user and an HttpOnly `session` cookie; 401 `Incorrect username or password.` |
| `GET /api/auth/me` | 200 with the logged-in user, or 401. The website calls this on load |
| `POST /api/auth/logout` | 204; deletes the session row and clears the cookie |

Usernames are 3–50 letters, numbers, `.`, `_`, or `-`; passwords need 8–128
characters; at least one activity preference (Music, Arts, Food, Outdoors,
Social) is required. Emails are stored lowercase. Sessions last 7 days and only
a SHA-256 hash of each token is saved in `user_sessions`. The cookie is limited
to `/api` with `SameSite=Lax`; set `SESSION_COOKIE_SECURE=true` when served over
HTTPS. A database outage returns a safe 503. There is no rate limiting or email
verification yet.

The events feed and both demo endpoints require the same session cookie as
`/api/auth/me`. They return 401 for missing or invalid sessions, including
after logout. Register, login, logout, and health checks stay accessible
without a session.

Register new signed-in routers under `protected` in `app/main.py`. If a
handler also needs the user record, inject `Depends(require_user)` from
`app/routes/auth.py`.

### Profile (FV-103)

`PATCH /api/auth/me` changes the signed-in user's `display_name` and/or
`activity_preferences` (leave a field out to keep it) and returns the updated
account. The registration rules apply: a non-blank display name of at most 100
characters, and one to five of Music, Arts, Food, Outdoors, Social (duplicates
removed). An empty body, any other field (username, email, password, an ID), or
an invalid value returns 422 and changes nothing. There is no user ID in the
request, so only the session's own account can change. Tests:
`tests/test_profile.py` and `tests/live_profile.py` (two accounts).

### Following and followers (FV-92)

When A follows B, B appears in A's Following list, and A appears in B's
Followers list. Each account manages its own outgoing follows. All five
endpoints use the login session cookie and return 401 without a valid session.

| Endpoint | Result |
| --- | --- |
| `GET /api/users/search?username=alex` | 200 with exact username matches, ignoring case and excluding the signed-in account. No matches returns `[]`. |
| `GET /api/following` | 200 with the accounts you follow. |
| `GET /api/followers` | 200 with the accounts that follow you. |
| `PUT /api/following/{user_id}` | 204 when following, including a repeat request. 400 for self-follow, 404 for an unknown user. |
| `DELETE /api/following/{user_id}` | 204 after ensuring you do not follow that account. A repeat request also returns 204. |

Each result in a search or list has `id`, `username`, and `display_name`
(which can be null for older accounts). Use the target's `id` in the URL
for PUT and DELETE. Both requests take an empty body.

`code/start_project.sh` applies `003_user_follows.sql` when starting the stack.
With PostgreSQL running and the `DB_*` variables set, run
`python -m unittest discover -s tests -p live_follows.py -v` from this folder.

### Private friend messaging (FV-100)

Signed-in users can open private conversations with mutual followers, send messages, and retrieve message history. Conversations and messages are stored in PostgreSQL and remain available after refreshing the website.

All endpoints require a valid login session. The sender's identity is obtained from the authenticated session rather than supplied by the client.

| Endpoint | Result |
| --- | --- |
| `POST /api/friend-chat/conversations/{friend_id}` | 200 with an existing or newly created conversation. 403 if the accounts are not mutual followers. |
| `POST /api/friend-chat/{conversation_id}/messages` | 200 with the stored message and timestamp. 400 for whitespace-only messages. 403 for unauthorized access. |
| `GET /api/friend-chat/{conversation_id}/messages` | 200 with message history in chronological order. 403 for unauthorized access. |
| `GET /api/friend-chat/conversations` | 200 with conversations belonging to the signed-in user. |

Messages must contain non-whitespace text and cannot exceed 2000 characters. Invalid request bodies return 422. Each send request includes a client-generated UUID (`client_message_id`) to prevent duplicate messages when a request is retried.

Missing or invalid sessions return 401. Database failures return a safe 503 response.

SQL and messaging logic live in `app/friend_chat.py`; API endpoints are defined in `app/routes/friend_chat.py` and registered under the protected router in `app/main.py`.

Database tables are created by migration `006_friend_chat.sql`, which is applied automatically by `start_project.sh`.

Automated tests:

- `tests/test_friend_chat.py`: four unit tests covering message sending, retrieval, blank messages, and authorization.
- `tests/test_friend_chat_api.py`: eight API tests covering conversation creation, message sending, retrieval, validation, authorization, conversation listing, and database error handling.

Run the FV-100 tests from `AI_Movie_Chatbot` after installing the development dependencies:

```bash
python -m unittest discover -s tests -p "test_friend_chat*.py" -v
```

All 12 FV-100 automated tests passed. The full backend regression suite passed all 226 tests.

Manual localhost testing with three accounts verified message persistence, sender identity, timestamps, unauthorized access rejection, duplicate prevention, failed message retry, and private conversation listing.

### Sample events

`GET /api/events?limit=10&offset=0` returns one page of upcoming events from
`app/data/sample_events.json` (fictional demo data): events that have ended are
hidden, the rest are sorted by start time (ties by ID), and `next_offset` is the
offset of the next page or `null` on the last one. `GET /api/events/{event_id}`
returns one event, or 404. Each event has `id`, `title`, `category`, `start`,
`end` (ISO 8601 with a UTC offset, Boston local time), `location` (may be null),
and `description`. Both routes require login.

The tests use `tests/fixtures/catalog_events.json` and a fixed reference time
instead of the demo file, so editing the demo events never breaks them.

### Chat recommendations (FV-125) and chat history (FV-121)

The chat panel sends free text to `POST /api/chat` (`{ "message": "music this friday after 6pm" }`).
`app/chat.py` runs the FV-124 parser, then keeps the upcoming catalog events that
match **every** constraint: category, Boston calendar date (an event crossing
midnight counts on both days), start time (`after`/`before`/`at`), and place
(`app/place_matching.py`: the location contains the requested place as whole
words, ignoring case, punctuation, and a leading "the"; a landmark such as
"Fenway Park" also matches its neighborhood). It returns
`{ interpretation, events }` with at most 10 events in start order. When the
request names no category, events in the user's activity preferences come first
(FV-127, applied before the 10-event cut; a Profile change applies to the next
message).
`needs_clarification: true` means the text was not understood; an empty `events`
list otherwise is an honest "no matches".

Each exchange is saved in `chat_messages` (migration `004_chat_messages.sql`) for
the signed-in user, as the parser output plus the matched event IDs. If saving
fails, the request returns 503 and the reply is not shown.
`GET /api/chat/history` returns that user's last 50 exchanges, oldest first, with
cards rebuilt from the current catalog: events that ended or were removed are
left out and counted in `unavailable_count`. `DELETE /api/chat/history` clears
only that user's history. Both use the session; there is no user ID to change.
SQL lives in `app/chat_history.py`; tests in `tests/test_chat.py`,
`tests/test_chat_history.py`, and `tests/live_chat_history.py` (two accounts).

### My Plans (FV-95)

Each signed-in user can save upcoming catalog events to My Plans. Only the event
ID is stored (`user_plans`, migration `005_user_plans.sql`, one row per user and
event), so plans always show current catalog details. All three endpoints use
the session cookie and return 401 without one; there is no user ID to change.

| Endpoint | Result |
| --- | --- |
| `GET /api/plans` | 200 with `{ plans: [{ event, saved_at, ended }], unavailable_count }`, in start-time order. Ended plans stay listed with `ended: true` (the My Plans page shows them under Past); saved events no longer in the catalog are left out and counted in `unavailable_count`. |
| `PUT /api/plans/{event_id}` | 204 when saved, including a repeat request (no duplicate; the first `saved_at` is kept). 404 for an unknown event, 409 for an event that has already ended. |
| `DELETE /api/plans/{event_id}` | 204 after ensuring the event is not in your plans, including ended, removed, or never-saved events. |

SQL lives in `app/plans.py`; tests in `tests/test_plans.py` and
`tests/live_plans.py` (two accounts). In the website, the Save button
(`src/components/SaveButton.jsx`) appears on event cards and in the details
view, and every copy shares one state (`src/plans.jsx`).

### Friends going

A friend is a **mutual follow** (you follow them and they follow you). Both
endpoints use the session cookie and check the mutual follow on every request,
so unfollowing from either side removes access immediately.

| Endpoint | Result |
| --- | --- |
| `GET /api/events/{event_id}/friends-going` | 200 with `{ friends: [{ id, username, display_name }] }`: friends who saved the event, by username. Empty when nobody is going; 404 for an unknown event. |
| `GET /api/friends/{user_id}/plans` | 200 with `{ friend, plans: [{ event }] }`: that friend's upcoming saved events in start order. 404 for anyone who is not a mutual follow (one-way followers, unknown accounts, yourself), so it never reveals whether an account exists. |

The event details view shows "Sam is going" (`src/components/FriendsGoing.jsx`),
and the Friends page has **See plans** for mutual follows. Tests:
`tests/test_friends_going.py` and `tests/live_friends_going.py` (three accounts).

### FV-118 / FV-124 request parsing (API only)

The chat UI now uses `POST /api/chat` above; this endpoint stays available in
`/docs` for checking the parser on its own. Try `music`,
`Music on 2026-11-01`, or `music in Boston next Friday after 6 pm`. The
parser also accepts single constraints such as `Saturday`, `after 6 pm`,
or `near Fenway`. Invalid dates and requests like `music and food` ask
for clarification.

`POST /api/demo/parse-event-request` accepts `{ "message": "music" }` and calls
`parse_event_request`. This action sends no event list and does not call the
FV-117 filter or a model. The endpoint only parses text; it does not
recommend events or complete FV-99.

The response includes `category`, `date` (YYYY-MM-DD), `time` (24-hour HH:MM),
`time_operator` (after/before/at), `location`, `location_operator` (in/near),
`timezone` (America/New_York), and `needs_clarification`. A bare weekday
or `this Friday` means the next occurrence including today; `next Friday`
means Friday of the next Monday–Sunday week. The recommendation flow is
responsible for matching events against the catalog and interpreting location
operators.

### FV-117 event filtering (API only)

The chat UI no longer has a filter mode (the recommendation flow replaces it);
the endpoint stays available in `/docs` with examples like:

- `{"category":"Music"}` returns two samples.
- `{"category":"Music","date":"2026-11-21"}` returns one.
- `{"date":"2026-11-21"}` returns the two samples on that date.
- `{}` returns every event loaded in the list so far; `{"category":"Music","date":"2026-11-22"}` returns none.

`POST /api/demo/filter-events` takes optional `category` and `date`, plus the
browser's full existing fictional `events` list, and calls `filter_events`.
The list is client-supplied demo data, not an authoritative catalog. After
session validation, filtering needs no database, external model, or parser.
Natural-language text is not accepted in filter mode. This is not complete FV-99.


- `app/main.py`: `create_app()` creates FastAPI and registers feature routers.
  The exported `app` is Uvicorn's entry point. Importing it does not run a server.
- `app/routes/health.py`: a complete small route with a typed JSON response.
- `app/database.py`: reads server environment settings and opens one connection
  per operation. Its context manager commits on success, rolls back on error,
  and always closes the connection. Sync routes using it should use `def` so
  FastAPI runs blocking database work in its thread pool.
- `tests/test_api.py`: checks the API contract, docs, factory, and import safety.

For a new feature, create a module under `app/routes/` using `APIRouter`, define
its request/response models, and register the router inside `create_app()`.
For example, an events router with `@router.get("/events")`, registered using
`application.include_router(events.router, prefix="/api", tags=["events"])`,
serves `/api/events`. Add tests for the feature's behavior and failure cases.
Routes appear automatically in `/docs` and `/openapi.json`.

For database access inside a synchronous route or service:

```python
from app.database import get_connection

with get_connection() as connection:
    with connection.cursor() as cursor:
        cursor.execute("SELECT username FROM users WHERE id = %s", (user_id,))
        row = cursor.fetchone()
```

Pass user values as query parameters, as above. Feature owners add their own
authorization and schemas. Do not log the connection options or driver exception
messages: they can contain credentials.

## Server configuration

The default Docker setup supplies dummy local settings matching `User_Database`;
no `.env` is needed. For another existing database, copy `.env.example` to `.env`
inside `AI_Movie_Chatbot`, replace every placeholder, and rebuild/recreate the
backend. Compose loads this folder's `.env`; exported shell variables take
precedence. Those overrides configure the API connection, not PostgreSQL's
initialization or its existing accounts. Avoid a separate `.env` in `code/` or the repository root so Compose
does not pick up competing settings.

| Variable | Purpose |
| --- | --- |
| `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Required by the Python helper; Docker supplies defaults |
| `DB_PORT` | Defaults to 5432; valid range 1–65535 |
| `DB_CONNECT_TIMEOUT` | Connection timeout in seconds, 2–5; defaults to 3 |
| `DB_STATEMENT_TIMEOUT_MS` | PostgreSQL query timeout in milliseconds, 1–5000; defaults to 2000 |

Use `database` inside Docker and `127.0.0.1` for a native Python server talking
to the local published database port. A single host is supported. Connection
timeouts apply to connection attempts; hostname resolution also depends on the
local DNS service. The default Docker service name resolves on its shared network.
Missing/invalid settings produce a safe diagnostic 503, while liveness and docs
remain usable. Native Python reads exported environment variables; it does not
automatically load `.env`. Git and Docker ignore secret-bearing `.env` files.

## Run checks

With the local virtual environment activated, from `AI_Movie_Chatbot`:

```bash
python -m pip install -r requirements-dev.txt
python -m pip check
python -m unittest discover -s tests -v
```

Tests use FastAPI's TestClient and Python's built-in unittest runner. They need
neither a running server nor PostgreSQL. With the local database environment
variables above configured and PostgreSQL running, also run the explicit live
connection/cleanup/timeout tests:

```bash
python -m unittest discover -s tests -p live_database.py -v
python -m unittest discover -s tests -p live_auth.py -v
```

`live_auth.py` registers, logs in, and logs out a temporary account against the
real database, checks what is stored, and deletes the account afterwards.

These verify connection cleanup after success and failure, a real query timeout,
and a bounded connection attempt to a deliberately unresponsive local server.
Also check the real Docker/nginx path
after changing startup or proxy configuration. From the repository's `code` folder:

```bash
bash start_project.sh
docker compose --project-directory AI_Movie_Chatbot ps
curl --fail http://localhost:8080/api/health
curl --fail http://localhost:8080/docs
curl --fail http://localhost:8080/openapi.json
curl --fail http://localhost:3000/api/health/database
curl -i http://localhost:8080/does-not-exist
```

Expect healthy `app` and `web` containers, HTTP 200 for health/docs/schema,
and HTTP 404 for the last request. For a live outage check, stop PostgreSQL,
expect a safe 503 at the frontend diagnostic URL and 200 at `/api/health`, then
start PostgreSQL and confirm recovery:

```bash
docker compose --project-directory User_Database stop database
curl -i http://localhost:3000/api/health/database
curl --fail http://localhost:3000/api/health
docker compose --project-directory User_Database start database
```

For repeatable HTTP assertions with Python 3's standard library, run from the
`code` folder after startup:

```bash
python3 AI_Movie_Chatbot/tests/check_stack.py
```

While the database is stopped, add `--expect-database-down`. For a local Vite
server, add `--base-url http://localhost:5173`. These checks cover JSON success,
safe database failure, liveness, and proxy forwarding of unknown API routes.

Stopping/starting the database preserves its volume. The separate
`code/stop_project.sh` deliberately deletes local data. Shut down frontend and backend
before taking the database Compose project down, because they use its network.

## Dependency versions

`requirements.txt` pins both runtime packages and their resolved dependencies.
`requirements-dev.txt` adds the pinned HTTP test client and its extra dependencies.
The production image installs only `requirements.txt`.

To update dependencies, use a fresh Python 3.12 virtual environment, install the
chosen FastAPI/Uvicorn/psycopg[binary]/watchfiles versions, and run `python -m pip freeze` to regenerate the
runtime pins. Install the chosen httpx2 version afterward and update only the
extra test pins in `requirements-dev.txt`. Run `pip check`, the tests, and the
Docker checks before committing the updated versions.
