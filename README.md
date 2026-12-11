# Boston Events Planner (CS673 Team 1)

A web application that helps students, local residents, and tourists find
activities in Boston and nearby areas and make plans with friends. Users create
an account, browse upcoming events, filter them by category and date, and ask a
chat assistant for events in plain language. When the rule-based parser cannot
read a request, an AI model (Google Gemini) turns it into search filters. Users
can save events to My Plans, follow friends, see which friends are going, and
message mutual friends in a private chat.

The project started as an "AI Movie Recommendation Chat Bot" (Iteration 0) and
changed direction to event planning at the 10/23 team meeting. Some folder and
database names, such as `AI_Movie_Chatbot/` and `movie_users`, keep the old
name so existing setups keep working.

| Folder | Iteration 3 deliverable |
| --- | --- |
| [`code/`](code/) | Runnable source code and tests |
| [`doc/`](doc/) | Presentation, SPPP, risk management, SDD, STD, progress report, meeting minutes, demo questions |
| [`demo/`](demo/) | Links to the final presentation, code walkthrough and final demo videos |
| `README.md` | This file |

## Status: Iteration 3

| Works now | Future work |
| --- | --- |
| Register, log in, and log out (scrypt password hashes, server-side sessions, HttpOnly cookie); login required on every event, chat, plan, friend, and message route | Group chats |
| Events, My Plans, Friends, and Profile views; a reload keeps you signed in | Personal and group calendars, custom events |
| 38-event fictional Boston demo catalog with Load More and an event details view in Boston time | A real Boston event data source |
| Chat that understands category, date, weekday, time, and place ("music this friday after 6pm near Fenway"), with event cards, clarification, honest "no matches", and per-account chat history | Notifications, online deployment |
| **New:** AI fallback for requests the parser cannot read ("My last exam is the day after tomorrow, and I want to celebrate that evening with a big bowl of noodles in Allston"). Gemini returns the same filters, "Thinking…" shows while it works, and any model problem falls back to the usual clarification | |
| **New:** private chat between mutual friends from Friends → Message. Messages arrive within about 2 seconds, history is kept, a failed send can be retried without duplicates, and no one else can list, read, or send | |
| My Plans, follow and follow back, "friends going" for mutual follows, editable display name and preferences | |
| Responsive layout for phone, tablet, and desktop; automatic PR checks (Python, live PostgreSQL, frontend tests, and build) | |

Everything runs locally in Docker; nothing is deployed online yet. The AI
fallback calls Google's Gemini API from the Python server when a key is set up
(see below).

## Quick start

Requires Docker Desktop (on Windows, use an Ubuntu/WSL terminal). From the
repository root:

```bash
cd code
./start_project.sh
```

When it prints **"The project is ready!"**, open:

| Address | What it is |
| --- | --- |
| http://localhost:3000 | The web app: register, log in, browse, filter, chat, message friends |
| http://localhost:8080/docs | Interactive API documentation (Swagger UI) |
| http://localhost:3000/api/health/database | Checks the React → Python → PostgreSQL chain |

**After pulling new changes, rerun `./start_project.sh`.** It applies new
database migrations, such as the private chat tables, and keeps your data.
Restarting Docker alone does not.

Full setup, troubleshooting, and the destructive cleanup script
(`code/stop_project.sh` deletes the local database) are in
**[code/HOW_TO_START_AND_STOP_PROJECT.md](code/HOW_TO_START_AND_STOP_PROJECT.md)**.

### Optional: turn on the AI fallback

Without a key, the chat works as before, using only the rule-based parser. To
turn on Gemini, get a free API key from [Google AI Studio](https://aistudio.google.com/)
and create `code/AI_Movie_Chatbot/.env` with only these two lines, then rerun
`./start_project.sh`:

```bash
AI_API_KEY=your-key-here
AI_MODEL=gemini-3.5-flash-lite
```

- Do not copy `.env.example` for this. Its database placeholders replace the working defaults and break the database connection.
- `.env` is git-ignored, and the key stays on the server. It is never sent to the browser.
- The free tier allows 15 model requests per minute. When the model is busy or fails, the chat shows its usual "Could you rephrase that?".
- Checked demo questions are in [`doc/iteration3-demo-questions-monday.md`](doc/iteration3-demo-questions-monday.md) and [`doc/iteration3-demo-questions-tuesday.md`](doc/iteration3-demo-questions-tuesday.md).

## Architecture

```
Browser ──► React 19 + Vite (:3000) ──/api──► FastAPI + Uvicorn (Python 3.12) ──► PostgreSQL 17
                                     nginx (:8080) ──┘              │
                                                                    └──► Google Gemini API (optional)
```

All three parts run as Docker Compose services on one network. The browser
never sees database credentials or API keys; only the Python server talks to
the database and to Gemini. Gemini is called only for chat requests the
rule-based parser cannot read. The server waits up to 15 seconds for it, and
the browser waits 25. The design is described in the SDD (see Documents).

## Repository layout

| Folder | Contents |
| --- | --- |
| [`code/Web_Application/`](code/Web_Application/README.md) | React frontend: `src/App.jsx`, views (Events, My Plans, Friends, Profile), components (event feed, filters, chat panel, private chat, login/registration forms), form preview pages |
| [`code/AI_Movie_Chatbot/`](code/AI_Movie_Chatbot/README.md) | Python FastAPI backend: `app/routes/` (health, auth, events, chat, plans, follows, friends going, private chat), `app/ai_parser.py` (Gemini fallback), `app/private_chat*.py` (message storage and permissions), `app/users.py` and `app/passwords.py` (accounts), `app/data/sample_events.json`, nginx config, and `tests/` |
| [`code/User_Database/`](code/User_Database/README.md) | PostgreSQL service: `init.sql` and versioned `migrations/` (`006_private_chats.sql` adds private chat) |
| `code/start_project.sh`, `code/stop_project.sh` | Start everything with one command; remove everything (including data) |
| [`code/browser_checks/`](code/browser_checks/README.md) | Playwright scripts that click through the demo with real accounts |
| [`doc/`](doc/) | Team documents and the Iteration 3 demo questions; earlier submissions are in [`doc/iteration1/`](doc/iteration1/) and [`doc/iteration0/`](doc/iteration0/) |
| `demo/`, `misc/` | Demo videos; other material |

## Tests

From `code/AI_Movie_Chatbot/`, with Python 3.12 and `requirements-dev.txt` installed:

```bash
python -m unittest discover -s tests -v                        # 239 unit tests, no database or model key needed
python -m unittest discover -s tests -p "live_*.py" -v          # 43 live tests against the running PostgreSQL
```

The AI tests mock Gemini, so they need no key or network. The live tests
include the private chat checks with three accounts: mutual friends can send
and read, and a third account cannot list, read, or send.

From `code/Web_Application/`: `npm ci && npm test && npm run build` (105 frontend tests).
Browser checks of the full demo story are in [`code/browser_checks/`](code/browser_checks/).
Every pull request runs these suites automatically (`.github/workflows/pr-checks.yml`).

Static analysis: `bandit -r code/AI_Movie_Chatbot/app` reports no open findings.
Reviewed exceptions are marked `# nosec` with a reason.

## Development process

- **Branches:** one feature branch per Jira task (for example `feature/FV-117-event-filters`), merged into `main` through a pull request.
- **Tracking:** user stories, tasks, and sprints are in Jira ([FV project](https://f26a1team1.atlassian.net/browse/FV)). Defects go in GitHub Issues.
- **Releases:** each iteration ends with a GitHub release containing the code and the iteration's documents.
- **AI usage:** the course requires four layers of AI logging:
  1. the AIUsageLog sheet in the progress report
  2. an AI table in every document
  3. `[AI]` / `[HUMAN]` / `[HYBRID]` commit tags
  4. an `AI-USAGE SUMMARY` header at the top of every source file

## Documents

Team documents are written in the team Google Drive and exported to
[`doc/`](doc/) for each release (see [`doc/Readme.md`](doc/Readme.md) for the file list):

- SPPP: project proposal and plan, with the risk management sheet
- SDD: software design document
- STD: software test document
- Meeting minutes and the progress report (weekly reports and AI usage log)
- Iteration presentations

Iteration 3 working notes are also in `doc/`:
- [the team plan](doc/iteration3-team-plan.md)
- the private chat notes ([`FV-100-private-chat-storage.md`](doc/FV-100-private-chat-storage.md), [`FV-100-chat-permissions.md`](doc/FV-100-chat-permissions.md))
- the demo questions for the [rehearsal](doc/iteration3-demo-questions-monday.md) and the [presentation](doc/iteration3-demo-questions-tuesday.md)

## Team

| Member | Role |
| --- | --- |
| Junshuo Huang | Team Leader |
| Yung Cheng (Ryan) Chiu | Requirements Leader |
| Daniel Winnie | Design and Implementation Leader |
| Yuchen Xu | Configuration Leader |
| Jibek Kelgenbaeva | QA Leader |
| Ji Wu | Security Leader |

Introductions are in [team.md](team.md).

<!-- AI-USAGE: README rewritten with Claude Code (Claude Opus) from the repository, SPPP, and Jira; facts checked against the code and test run by Daniel Winnie. Iteration 2 status and test counts updated with Claude Code on 11/18/2026 from the CI run on 6a7e432. Iteration 3 status (private chat, Gemini fallback), AI setup, architecture, layout, test counts, and bandit result updated with Claude Code on 12/07/2026 from a local run on e3656e5. Iteration 3 release layout (doc/ and demo/ links) updated with Claude Code on 12/10/2026. -->
