# EstateIQ

EstateIQ is a real-estate research application for evidence-based residential
property research. It combines a FastAPI backend and Streamlit frontend with a
LangGraph workflow, Groq-powered language models, Tavily web search, and
PostgreSQL-backed conversation checkpoints and user preference memory.

## Backend structure

```text
backend/
  agents/       LangGraph state and workflow nodes
  api/          FastAPI routes, request/response models, and dependencies
  config/       Environment settings, Groq model, and PostgreSQL components
  db/           SQLAlchemy user/session models and pooled database sessions
  schemas/      Shared preference, locality, research, evidence, and report models
  services/     Discovery, price validation, research, ranking, and report logic
  tools/        Tavily search tools
  main.py       FastAPI application and resource lifecycle
frontend/       Streamlit application, API client, pages, and styles
migrations/     Alembic database migrations
tests/          Unit and API tests
```

### Main responsibilities

- `backend/config/settings.py`: reads required configuration from environment
  variables or the project `.env` file and reports missing variable names.
- `backend/agents/`: preference extraction, clarification interrupts, locality
  validation, research planning/execution, evidence processing, and reports.
- `backend/services/locality_discovery.py`: searches sources and uses
  deterministic locality extraction before optional structured extraction.
- `backend/services/price_validator.py`: deterministic listing validation with
  optional structured extraction fallback.
- `backend/services/research_executor.py`: executes the exact query in each
  planned research task and records failures without aborting other tasks.
- `backend/services/research_aggregator.py` and
  `backend/services/evidence_quality.py`: preserve source provenance and score
  source type, freshness, search relevance, and content completeness. The
  heuristic scores are not proof of factual accuracy.
- `backend/services/locality_ranker.py`: deterministic 100-point scoring using
  the existing price and evidence-quality reports. Missing components remain
  `None` and make the score provisional. The LangGraph report node calculates
  the ranking and stores it with the generated report.
- `backend/services/report_generator.py`: builds a structured investor report,
  filters property-price evidence by the requested property type, preserves
  source references, and validates supported claims and citations.
- `backend/services/report_preparation.py`: creates a locality-scoped,
  source-checked investor brief for the customer-facing report.
- `backend/services/authentication.py`: Argon2 password hashing and signed,
  expiring JWT access tokens.
- `backend/db/models.py`: SQLAlchemy `User` and `ResearchSession` models. The
  SQLAlchemy pool and LangGraph persistence both use the configured
  `DATABASE_URL`; the checkpointer and preference store share one bounded
  PostgreSQL pool for the application lifespan.
- `backend/api/`: exposes authentication, user-owned research sessions,
  health, and authenticated preference retrieval.

## Configuration

Copy `.env.example` to `.env` and set:

```text
GROQ_API_KEY=your-groq-api-key
TAVILY_API_KEY=your-tavily-api-key
LLM_MODEL=your-configured-groq-model-id
DATABASE_URL=your-neon-postgresql-connection-string
JWT_SECRET_KEY=at-least-32-random-bytes
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
CORS_ORIGINS=http://localhost:3000,http://localhost:5173,http://localhost:8501
```

Generate a signing key locally, then put its output in `.env`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The application checks the required service settings, including a 32-byte
minimum JWT key, at startup. Startup fails if required configuration or
PostgreSQL persistence initialization fails. `GET /health` reports application
status, database connectivity, and whether persistence is initialized; it
returns `503` when unhealthy. CORS permits only the origins listed in
`CORS_ORIGINS`; configure this list for your frontend. Secrets are not included
in health responses.

## Database migrations

The migration creates `users` and `research_sessions` in the same PostgreSQL
database used by LangGraph. `users.email` and `research_sessions.thread_id`
have unique indexes; each session has an indexed `user_id` foreign key with
`ON DELETE CASCADE`.

The tables are:

| Table | Columns |
| --- | --- |
| `users` | `id` UUID primary key, `full_name`, unique indexed `email`, `hashed_password`, `is_active` (true by default), `created_at`, `updated_at` |
| `research_sessions` | `id` UUID primary key, `user_id` foreign key to `users.id`, unique indexed `thread_id`, optional `title`, `status`, `created_at`, `updated_at` |

One user can own many research sessions; each thread belongs to exactly one
user.

Run migrations after configuring `DATABASE_URL` and before starting the API:

```powershell
python -m alembic upgrade head
```

To roll back the initial schema migration:

```powershell
python -m alembic downgrade base
```

## Install and run (Windows PowerShell)

Use Python 3.10 or newer. You will also need a PostgreSQL database and API
credentials for Groq and Tavily.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and provide the required values.
python -m alembic upgrade head
uvicorn backend.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the interactive API documentation.

## Run the Streamlit frontend

In a second PowerShell terminal, from the project root:

```powershell
Copy-Item frontend\.env.example frontend\.env
.\.venv\Scripts\Activate.ps1
streamlit run frontend/app.py
```

Open `http://localhost:8501`. The frontend reads `API_BASE_URL` from
`frontend/.env` and defaults to `http://localhost:8000`. Research reports
include a one-page, source-linked investor-brief PDF download; the research
API itself returns JSON.

## API endpoints

For a complete frontend integration guide with request/response examples,
authentication, error handling, and Render/CORS setup, see
[API_GUIDE.md](./API_GUIDE.md).

- `GET /` — service links to API docs and health.
- `GET /health` — application and PostgreSQL health.
- `POST /api/v1/auth/register` — create an account.
- `POST /api/v1/auth/login` — return a bearer access token.
- `GET /api/v1/auth/me` — get the authenticated user's safe profile.
- `POST /api/v1/auth/logout` — return client logout guidance.
- `POST /api/v1/research/sessions` — create an owned session and initialize
  its LangGraph checkpoint.
- `GET /api/v1/research/sessions?limit=20&offset=0` — list only the current
  user's sessions.
- `POST /api/v1/research/sessions/{thread_id}/generate` — start research for
  an owned session.
- `POST /api/v1/research/sessions/{thread_id}/resume` — resume an owned
  clarification interrupt.
- `GET /api/v1/research/sessions/{thread_id}` — get an owned session and its
  saved research result.
- `DELETE /api/v1/research/sessions/{thread_id}` — delete the owned session
  and its graph checkpoints.
- `GET /api/v1/preferences/me` — read the authenticated user's saved
  preferences.
- `POST /api/v1/preferences/me` — create the authenticated user's saved
  preferences.
- `PUT /api/v1/preferences/me` — replace the authenticated user's saved
  preferences for future research.

### Register and log in

```http
POST /api/v1/auth/register
Content-Type: application/json

{
  "full_name": "Harsh Rawat",
  "email": "user@example.com",
  "password": "StrongPassword123"
}
```

Registration returns only the user's ID, full name, email, and creation time.
Passwords must be at least 12 characters and include uppercase, lowercase,
and numeric characters.

```http
POST /api/v1/auth/login
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "StrongPassword123"
}
```

The response contains `access_token`, `token_type`, `expires_in`, and a safe
user profile. Send the token on protected routes:

```http
Authorization: Bearer <access_token>
```

### Create and run a research session

```http
POST /api/v1/research/sessions
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "title": "Delhi apartment research"
}
```

The backend generates the session and thread UUIDs and links them to the
authenticated account. The client cannot choose the owning user or thread ID.
Start research with the returned `thread_id`:

```http
POST /api/v1/research/sessions/<thread_id>/generate
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "query": "I want to invest 60 lakh in Delhi. I prefer apartments and my horizon is 7 years."
}
```

If the response has `status: "needs_clarification"`, resume the same owned
thread:

```http
POST /api/v1/research/sessions/<thread_id>/resume
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "answer": "I prefer apartments and my investment horizon is 7 years."
}
```

Every research operation first looks up the session by both `thread_id` and the
authenticated user's ID. A session owned by another user and a nonexistent
session both return `404`; graph state is never loaded before this check. The
same authenticated ID is passed to LangGraph config and the existing preference
memory namespace `("users", user_id, "investment_preferences")`.

Access tokens are stateless and expire after `ACCESS_TOKEN_EXPIRE_MINUTES`.
Logout does not revoke a token; the frontend must discard it, and it remains
valid until expiry. No refresh token or revocation list is implemented.

## Tests

Run unit and API tests without calling Groq, Tavily, or Neon:

```powershell
python -m pytest tests -q
```

Live integration scripts are opt-in and should only be run with configured
credentials and database access.

To check Neon connectivity without writing data:

```powershell
python test_neon.py
```

To test LangGraph setup, graph compilation/invocation, checkpoint persistence,
and isolated long-term memory persistence against Neon, use random test thread
and user identifiers. This writes a small, isolated test record and does not
delete or reset database data:

```powershell
$env:ESTATEIQ_RUN_NEON_INTEGRATION = "1"
python -m pytest tests/integration/test_neon_persistence.py -q
Remove-Item Env:ESTATEIQ_RUN_NEON_INTEGRATION
```

## Current limitations

- LangGraph checkpointer and preference store share one reconnectable,
  health-checked PostgreSQL pool with keepalive settings. Database startup
  errors fail startup; transient health-check failures return `503`.
- Research generation still depends on valid Groq and Tavily credentials.
- Existing LangGraph checkpoint tables and serialized state remain unchanged.
  Checkpoints without a corresponding owned `research_sessions` record are not
  accessible through the authenticated research API.
- Source quality scores are transparent heuristics; they do not establish that
  a source is factually correct or that a listing is still available.
- The structured report is constrained to supplied evidence IDs and category
  provenance, but automated code cannot prove every natural-language claim
  semantically.
