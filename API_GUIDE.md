# EstateIQ Backend API Guide

This guide is for frontend developers integrating with the EstateIQ FastAPI
backend. It describes the routes currently registered in `backend/main.py`
and their actual request and response models.

## Base URL and interactive docs

Use the public URL of the deployed Render web service as the API base URL,
without a trailing slash. For example:

```text
https://<your-render-service>.onrender.com
```

Local development defaults to `http://localhost:8000`. The backend serves
interactive OpenAPI documentation at `/docs` and the OpenAPI JSON at
`/openapi.json`. The root route (`/`) also returns the docs and health paths.

All paths below are relative to the base URL. JSON request bodies use
`Content-Type: application/json`.

## Authentication

Register or log in, then send the returned access token on every protected
request:

```http
Authorization: Bearer <access_token>
```

Tokens expire according to the backend's `ACCESS_TOKEN_EXPIRE_MINUTES`
setting (30 minutes by default). There is no refresh-token endpoint.
`POST /api/v1/auth/logout` does not revoke a stateless token; the frontend
should discard it when logging out. A logged-out token remains valid until it
expires.

## Endpoint index

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/` | No | Service name and links to docs and health |
| `GET` | `/health` | No | Application, database, and persistence health |
| `POST` | `/api/v1/auth/register` | No | Create an account |
| `POST` | `/api/v1/auth/login` | No | Sign in and receive a bearer token |
| `GET` | `/api/v1/auth/me` | Yes | Get the signed-in user's profile |
| `POST` | `/api/v1/auth/logout` | Yes | Get logout guidance; client discards token |
| `POST` | `/api/v1/research/sessions` | Yes | Create a research session |
| `GET` | `/api/v1/research/sessions` | Yes | List the signed-in user's sessions |
| `POST` | `/api/v1/research/sessions/{thread_id}/generate` | Yes | Run research for a new session |
| `POST` | `/api/v1/research/sessions/{thread_id}/resume` | Yes | Answer a clarification and continue |
| `GET` | `/api/v1/research/sessions/{thread_id}` | Yes | Get session and saved research result |
| `DELETE` | `/api/v1/research/sessions/{thread_id}` | Yes | Delete session and graph checkpoint |
| `GET` | `/api/v1/preferences/me` | Yes | Get the signed-in user's saved preferences |
| `POST` | `/api/v1/preferences/me` | Yes | Create the signed-in user's saved preferences |
| `PUT` | `/api/v1/preferences/me` | Yes | Replace the signed-in user's saved preferences |
| `GET` | `/api/v1/preferences/{user_id}` | Yes | Get preferences if `user_id` is the caller |
| `POST` | `/api/v1/research` | Yes | Legacy: run research using a supplied `thread_id` |
| `POST` | `/api/v1/research/{thread_id}/resume` | Yes | Legacy resume path |
| `GET` | `/api/v1/research/{thread_id}` | Yes | Legacy result-only path |

For frontend work, prefer the session routes. The three legacy routes remain
available for compatibility.

## Endpoint details

### `GET /`

No authentication. Example response:

```json
{
  "application": "EstateIQ",
  "docs": "/docs",
  "health": "/health"
}
```

### `GET /health`

No authentication. `200` means the database is connected and graph
persistence is initialized. `503` means the service is unhealthy.

```json
{
  "status": "ok",
  "application": "EstateIQ",
  "database_status": "connected",
  "persistence_initialized": true
}
```

### `POST /api/v1/auth/register`

No authentication. Creates an account and returns `201 Created`.

Request:

```json
{
  "full_name": "Asha Sharma",
  "email": "asha@example.com",
  "password": "StrongPassword123"
}
```

`full_name` must be 1-120 characters after trimming. The email must be valid.
The password must be 12-128 characters and contain a lowercase letter, an
uppercase letter, and a number.

Response (`201`):

```json
{
  "id": "a9ea90a4-d6e3-4f5c-b19c-92a5bd989213",
  "full_name": "Asha Sharma",
  "email": "asha@example.com",
  "created_at": "2026-12-08T12:00:00Z"
}
```

An email already in use returns `409`.

### `POST /api/v1/auth/login`

No authentication.

Request:

```json
{
  "email": "asha@example.com",
  "password": "StrongPassword123"
}
```

Response (`200`):

```json
{
  "access_token": "<JWT>",
  "token_type": "bearer",
  "expires_in": 1800,
  "user": {
    "id": "a9ea90a4-d6e3-4f5c-b19c-92a5bd989213",
    "full_name": "Asha Sharma",
    "email": "asha@example.com",
    "created_at": "2026-12-08T12:00:00Z"
  }
}
```

`expires_in` is seconds. Invalid credentials return `401`.

### `GET /api/v1/auth/me`

Requires a bearer token. Returns the same safe user profile as registration;
never includes the password or its hash.

### `POST /api/v1/auth/logout`

Requires a bearer token. Example response:

```json
{
  "message": "Logged out. Remove the access token from the client; this stateless token remains valid until it expires."
}
```

The client must remove its stored token.

### `POST /api/v1/research/sessions`

Requires a bearer token. Creates a session owned by the signed-in user and
initializes its graph checkpoint. The server generates `session_id` and
`thread_id`; do not provide either in the request.

Request:

```json
{
  "title": "Delhi apartment research"
}
```

`title` is optional and, if supplied, must be 1-200 non-blank characters.

Response (`201`):

```json
{
  "session_id": "a9ea90a4-d6e3-4f5c-b19c-92a5bd989213",
  "thread_id": "3dfb2cda-2023-4b88-a3d6-4b75aa4f8e11",
  "user_id": "b473e38a-b101-4f07-8827-d960726dce70",
  "title": "Delhi apartment research",
  "status": "created",
  "created_at": "2026-12-08T12:00:00Z",
  "updated_at": "2026-12-08T12:00:00Z"
}
```

Keep the returned `thread_id`; use it in the following research calls.

### `GET /api/v1/research/sessions`

Requires a bearer token. Lists only the caller's sessions, newest first.

Optional query parameters:

| Parameter | Default | Constraints |
| --- | --- | --- |
| `limit` | `20` | 1-100 |
| `offset` | `0` | 0 or greater |

Example: `GET /api/v1/research/sessions?limit=20&offset=0`

Response:

```json
{
  "items": [
    {
      "session_id": "a9ea90a4-d6e3-4f5c-b19c-92a5bd989213",
      "thread_id": "3dfb2cda-2023-4b88-a3d6-4b75aa4f8e11",
      "title": "Delhi apartment research",
      "status": "created",
      "created_at": "2026-12-08T12:00:00Z",
      "updated_at": "2026-12-08T12:00:00Z"
    }
  ],
  "limit": 20,
  "offset": 0,
  "total": 1
}
```

### `POST /api/v1/research/sessions/{thread_id}/generate`

Requires a bearer token and a session created by the current user. This
endpoint can only be used while the session status is `created`; later attempts
return `409`.

Request:

```json
{
  "query": "I want to invest 60 lakh in Delhi. I prefer apartments and my investment horizon is 7 years."
}
```

The trimmed query must contain 1-20,000 characters.

Response shape:

```json
{
  "thread_id": "3dfb2cda-2023-4b88-a3d6-4b75aa4f8e11",
  "status": "needs_clarification",
  "message": "Please clarify your investment preferences.",
  "preferences": null,
  "missing_fields": ["investment_horizon_years"],
  "locality_rankings": null,
  "report": null,
  "errors": []
}
```

The response fields are:

| Field | Meaning |
| --- | --- |
| `thread_id` | The session's graph thread identifier |
| `status` | Workflow status. Examples include `needs_clarification`, `no_localities_found`, `completed`, and `completed_with_warnings`; it is a string, not a fixed API enum |
| `message` | Optional clarification prompt |
| `preferences` | Extracted investment preferences, or `null` until available |
| `missing_fields` | Preference details the workflow still needs |
| `locality_rankings` | Ranked locality data when available, otherwise `null` |
| `report` | Structured report when available, otherwise `null` |
| `errors` | Non-fatal workflow warnings; may include `"One or more research tasks failed."` |

If the query names one or more localities, the workflow searches for
residential evidence that places each locality in the requested city before
price validation and research. If a locality cannot be verified, the session
asks the user to correct it or say they have no locality preference. If no
locality is specified, the workflow discovers and researches candidates in the
requested city, then returns the five highest-scoring localities. The existing
score requires research evidence, so candidates are researched before the
final top five are selected. A new query without a locality does not reuse an
older saved locality.

Preference data can include `budget_inr`, `preferred_cities`,
`preferred_localities`, `property_type`, `investment_horizon_years`, and
`risk_tolerance`. Property types are `apartment`, `independent_house`, `plot`,
or `commercial`; risk values are `low`, `medium`, or `high`.

If `status` is `needs_clarification`, send the user's answer to the resume
endpoint. Otherwise, show or store the returned research data. Research can
take time; if the frontend request times out, check the session endpoint before
restarting anything.

### `POST /api/v1/research/sessions/{thread_id}/resume`

Requires a bearer token and an owned session that is currently waiting for
clarification.

Request:

```json
{
  "answer": "My investment horizon is 7 years and I have a medium risk tolerance."
}
```

`answer` must contain 1-20,000 non-blank characters. Response is the same
`ResearchResponse` shape as the generate endpoint. A session not awaiting
clarification returns `409`.

### `GET /api/v1/research/sessions/{thread_id}`

Requires a bearer token and an owned session. Returns the session metadata
plus the current research response, or `null` if graph state has not yet been
saved.

```json
{
  "session_id": "a9ea90a4-d6e3-4f5c-b19c-92a5bd989213",
  "thread_id": "3dfb2cda-2023-4b88-a3d6-4b75aa4f8e11",
  "user_id": "b473e38a-b101-4f07-8827-d960726dce70",
  "title": "Delhi apartment research",
  "status": "completed",
  "created_at": "2026-12-08T12:00:00Z",
  "updated_at": "2026-12-08T12:05:00Z",
  "research": {
    "thread_id": "3dfb2cda-2023-4b88-a3d6-4b75aa4f8e11",
    "status": "completed",
    "message": null,
    "preferences": {
      "budget_inr": 6000000,
      "preferred_cities": ["Delhi"],
      "preferred_localities": [],
      "property_type": "apartment",
      "investment_horizon_years": 7,
      "risk_tolerance": "medium"
    },
    "missing_fields": [],
    "locality_rankings": [],
    "report": {
      "locality": "Example locality",
      "city": "Delhi",
      "executive_summary": "Example summary",
      "findings": [],
      "overall_risks": [],
      "data_gaps": [],
      "disclaimer": "Example disclaimer"
    },
    "errors": []
  }
}
```

The `research` object uses the same fields as the generate response. Treat
`research`, `preferences`, `locality_rankings`, and `report` as nullable where
shown by the API model.

The report is structured JSON and may contain `locality`, `city`,
`executive_summary`, `findings`, `risks`, `recommendations`, `sources`,
`locality_rankings`, `budget_compatibility`, `evidence_quality`, and
`due_diligence_checklist`, as well as `quick_summary`, `locality_overview`,
`budget_assessments`, `infrastructure_projects`, `advantages`,
`disadvantages`, and `investment_potential`. Claims in these narrative
sections include evidence IDs; unsupported claims are omitted by the report
validator. Budget assessments are recalculated using source-linked asking
prices for the selected property type, so apartment and independent-house
evidence are not mixed. Missing or conflicting evidence is reported as a gap
or unknown status, not as a verified conclusion.

The report remains a JSON API response. The Streamlit report page separately
offers a PDF download; there is no PDF API endpoint. Some report fields include
their own status/verdict values; use the OpenAPI schema for the complete
field-level contract.

### `DELETE /api/v1/research/sessions/{thread_id}`

Requires a bearer token and an owned session. Deletes both the session record
and its graph checkpoint.

Response:

```json
{
  "thread_id": "3dfb2cda-2023-4b88-a3d6-4b75aa4f8e11",
  "status": "deleted"
}
```

### `GET /api/v1/preferences/me`

Requires a bearer token. Returns the caller's saved preferences:

```json
{
  "user_id": "b473e38a-b101-4f07-8827-d960726dce70",
  "preferences": {
    "budget_inr": 6000000,
    "preferred_cities": ["Delhi"],
    "preferred_localities": [],
    "property_type": "apartment",
    "investment_horizon_years": 7,
    "risk_tolerance": "medium"
  }
}
```

Preferences may not exist until the research workflow has collected and saved
them; in that case the endpoint returns `404`.

### `POST /api/v1/preferences/me`

Requires a bearer token. Creates the caller's saved preferences when none
exist. The request body is a complete preference object:

```json
{
  "budget_inr": 8000000,
  "preferred_cities": ["Pune"],
  "preferred_localities": [],
  "property_type": "apartment",
  "investment_horizon_years": 5,
  "risk_tolerance": "medium"
}
```

Returns `201 Created` with the saved preferences. If preferences already
exist, returns `409 Conflict`; use `PUT` to replace them.

### `PUT /api/v1/preferences/me`

Requires a bearer token. Replaces the caller's saved preference profile. Send
the complete preference object shown above; omitted optional fields use their
schema defaults, so `preferred_localities` defaults to an empty list and
`risk_tolerance` defaults to `medium`. This is useful for updating preferences
after a research session. It affects saved preferences used by future research;
it does not rerun or alter an already completed report.

### `GET /api/v1/preferences/{user_id}`

Requires a bearer token. Same response as `/me`, but the path user ID must
match the authenticated user's ID. A different or missing user ID returns
`404`. Prefer `/api/v1/preferences/me` in the frontend.

## Legacy research paths

These authenticated routes are retained for backward compatibility. New
frontend code should use the `/sessions` routes above.

* `POST /api/v1/research` accepts `{"thread_id":"...","query":"..."}` and
  returns a `ResearchResponse`. The thread must already be an owned session
  with status `created`.
* `POST /api/v1/research/{thread_id}/resume` accepts
  `{"answer":"..."}` and returns a `ResearchResponse`.
* `GET /api/v1/research/{thread_id}` returns the result-only
  `ResearchResponse`; unlike the session detail route, it returns `404` if no
  research state is available.

## Errors and frontend handling

Errors use FastAPI's standard JSON format:

```json
{
  "detail": "Description of the error."
}
```

Common statuses:

| Status | Typical cause | Frontend action |
| --- | --- | --- |
| `401` | Missing/expired/invalid bearer token or invalid credentials | Clear token and send user to sign in |
| `404` | Session does not exist or is not owned by caller; saved preferences absent | Show unavailable/not-found state |
| `409` | Duplicate email, research already started, or session is not awaiting clarification | Explain conflict; do not blindly retry |
| `422` | Invalid request body or query parameters | Show field validation feedback |
| `502` | Graph/research operation failed | Show retry/support message; check session state before retrying |
| `503` | Health or persistence/auth service unavailable | Show temporary service-unavailable state |

Research session ownership is enforced on the server. A session belonging to
another account is reported as `404`; do not rely on client-side ownership
checks for security.

## Render deployment and browser CORS

Set the frontend's API base URL to the Render service's public URL, for
example:

```text
VITE_API_BASE_URL=https://<your-render-service>.onrender.com
```

Use the environment-variable naming convention expected by the frontend
framework. Do not put backend secrets in frontend environment variables or
browser code.

The backend reads `CORS_ORIGINS` as a comma-separated list of exact frontend
origins (scheme and host, no path), for example:

```text
CORS_ORIGINS=https://<your-frontend-domain>,http://localhost:3000
```

Add your friend's deployed frontend origin and any local development origins to
the Render backend's environment variables. CORS is not an API URL setting:
the frontend calls the Render backend URL, while the backend allowlists the
frontend's origin. The backend also requires `GROQ_API_KEY`, `TAVILY_API_KEY`,
`LLM_MODEL`, `DATABASE_URL`, and a `JWT_SECRET_KEY` of at least 32 bytes to
start.

## Suggested frontend integration flow

1. Register or log in; store the access token using the frontend's chosen
   secure client-side approach.
2. Attach `Authorization: Bearer <token>` to all protected API requests.
3. Create a research session and retain its returned `thread_id`.
4. Call the session's `/generate` endpoint with the user's natural-language
   investment query.
5. If the response status is `needs_clarification`, collect an answer and call
   `/resume`; repeat if another clarification is requested.
6. Render the `report`, `locality_rankings`, preferences, and any `errors`
   returned. For session history/reload, use the list and detail endpoints.
7. On logout, call `/logout` if desired and always remove the token locally.

The interactive `/docs` page and `/openapi.json` on the deployed service are
the source of truth if a response schema changes.
