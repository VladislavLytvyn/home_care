# Home Care API

A REST API for managing home care visits, built with Django + DRF + FastAPI as a test assignment.

---

## 1. Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/)

### Steps

```bash
# 1. Clone the repository
git clone <repo-url>
cd home_care

# 2. Copy the environment file and fill in the required values
cp .env.example .env
# Edit .env:
#   SECRET_KEY       — generate with: python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
#   POSTGRES_PASSWORD — any strong password
#   FASTAPI_API_KEY  — generate with: python -c "import secrets; print(secrets.token_hex(32))"

# 3. Start all services
docker compose up --build

# 4. Create a Django superuser (in a separate terminal)
docker compose exec django python manage.py createsuperuser
```

Once running, the following services are available:

| Service | URL |
|---|---|
| Django REST API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/api/schema/swagger-ui/ |
| ReDoc | http://localhost:8000/api/schema/redoc/ |
| Django Admin | http://localhost:8000/admin/ |
| FastAPI microservice | http://localhost:8001 |
| FastAPI docs | http://localhost:8001/docs |

### Running tests (Django)

```bash
docker compose exec django pytest
```

---

## 2. Business Logic

### Domain Model

The application manages four core entities:

- **User** — extended Django user with a `role` field (`caregiver` or `patient`). Staff users have admin access.
- **Duty** — a named task with a duration (e.g. "Blood pressure check — 00:15:00"). Managed exclusively through the Django Admin panel.
- **Visit** — a scheduled appointment between a caregiver and a patient.
- **DutyResult** — tracks whether a specific duty was completed (`done` / `not_done`) during a visit.

### Visit Lifecycle

Each visit goes through a strictly controlled status flow:

```
Scheduled → In Progress → Completed
          ↘           ↘
           Canceled    Canceled
                           ↓
           (automatic, via Celery)
Scheduled / In Progress → Missed  (when end_date_time has passed)
```

- **Completed** and **Canceled** are terminal states — no further transitions are allowed from them.
- The `MISSED` transition is performed exclusively by the Celery background task and cannot be triggered manually through the API.

### Visit Number Generation

Every visit receives an auto-generated zero-padded unique identifier (e.g. `0001`, `0042`). Instead of locking the entire `visits` table, a dedicated `VisitCounter` single-row table is used with `SELECT FOR UPDATE`. This ensures concurrent inserts only block each other for the instant it takes to increment one integer.

### Duties Constraint

A visit can have at most **5 duties**. This limit is enforced at the serializer level during both creation and update.

### Delete Strategy

As required by the task, deletion behaviour differs by visit status:

- **Completed visits** — soft-deleted (the `deleted_at` timestamp is set; the row remains in the database).
- **All other statuses** — hard-deleted (the row is permanently removed).

The default `VisitManager` automatically filters out soft-deleted visits from all API queries. The Django Admin uses a separate `all_objects` manager and displays soft-deleted records as well.

### Celery Periodic Task

A `mark_missed_visits` task runs every **5 minutes** (schedule seeded automatically via a migration). It finds all visits with status `Scheduled` or `In Progress` whose `end_date_time` is in the past and bulk-updates them to `Missed`.

### Caregiver Statistics

A dedicated endpoint — `GET /api/v1/visits/caregiver-stats/?caregiver_id=<id>` — returns the number of **unfinished visits** (`Scheduled` or `In Progress`) and **unfinished duty results** (`not_done`) for a specific caregiver. A caregiver can only query their own stats; staff can query any caregiver.

### Access Control

| Action | Who can perform it |
|---|---|
| Register | Anyone (public endpoint) |
| List / Retrieve visits | Authenticated caregiver or patient assigned to the visit |
| Create visit | Caregivers only |
| Update / Delete visit | The assigned caregiver of that visit (or staff) |
| Caregiver stats | The caregiver themselves or staff |

### API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/users/register/` | Register a new user |
| `GET` / `PUT` / `PATCH` | `/api/v1/users/me/` | View / update own profile |
| `POST` | `/api/v1/auth/token/` | Obtain JWT token pair |
| `POST` | `/api/v1/auth/token/refresh/` | Refresh JWT access token |
| `GET` | `/api/v1/visits/` | List visits (paginated, filterable) |
| `POST` | `/api/v1/visits/` | Create a visit |
| `GET` | `/api/v1/visits/{id}/` | Retrieve a visit |
| `PUT` / `PATCH` | `/api/v1/visits/{id}/` | Update a visit |
| `DELETE` | `/api/v1/visits/{id}/` | Delete a visit |
| `GET` | `/api/v1/visits/caregiver-stats/` | Unfinished visits & duties count |

**Filtering & sorting** on the list endpoint:

| Parameter | Type | Description |
|---|---|---|
| `caregiver` | integer | Filter by caregiver ID |
| `patient` | integer | Filter by patient ID |
| `status` | string (multi) | Filter by one or more statuses |
| `start_date_from` | date | Visits starting on or after this date |
| `start_date_to` | date | Visits starting on or before this date |
| `ordering` | string | One of `number`, `start_date_time`, `end_date_time`, `status` (prefix with `-` to reverse) |
| `limit` / `offset` | integer | LimitOffset pagination |

### Django Admin

The admin panel is customised for convenient management:

- **Duty** — searchable by name, ordered alphabetically.
- **Visit** — filterable by status, searchable by visit number and participant names, date hierarchy by `start_date_time`, inline `DutyResult` editing (max 5), grouped fieldsets, soft-deleted visits are visible.

### FastAPI Microservice

A lightweight read-only service (`GET /caregiver/{caregiver_id}/stats`) that queries the same PostgreSQL database directly using async SQLAlchemy (no Django ORM dependency). Authentication is done via a shared API key (`X-API-Key` header).

---

## 3. FastAPI Microservice — Architecture Notes

### What was implemented and why

The FastAPI service exposes a single read endpoint — `GET /caregiver/{caregiver_id}/stats` — that queries the **same PostgreSQL database** as the Django application directly, using async SQLAlchemy Core (no ORM). Authentication is handled via a shared API key (`X-API-Key` header).

This approach is knowingly an **anti-pattern** for a true microservice architecture: both services are tightly coupled through the database schema. If Django renames a table or column, the FastAPI service breaks silently.

The reason for choosing it deliberately was twofold:
1. **Demonstrate practical FastAPI experience** — routing, dependency injection, Pydantic schemas, async database access.
2. **Demonstrate the Repository pattern in FastAPI** — the `CaregiverRepository` class encapsulates all data access logic. The router never touches the database directly; it only calls repository methods. This makes the data layer easy to swap or mock in unit tests, regardless of how the underlying transport is implemented.

---

### How it should have been done — Event-driven / CQRS

In a production microservice architecture the two services should be fully decoupled. The recommended approach is **event-driven with a separate read model**:

```
Django (write side)
    │
    │  publishes events on every status change
    ▼
[Message broker: Redis Streams / RabbitMQ / Kafka]
    │
    │  consumes events, maintains own read-optimised store
    ▼
FastAPI (read side — own DB or schema)
    │
    ▼
Client (read queries answered independently of Django)
```

**How it works in practice:**

- Whenever Django creates or updates a visit (status change, duty result update), it publishes a lightweight event to the broker, e.g.:
  ```json
  { "event": "visit.status_changed", "visit_id": 42, "caregiver_id": 7, "new_status": "missed" }
  ```
- The FastAPI service runs a background consumer that processes these events and updates its own denormalised read store (e.g. a `caregiver_stats` table with pre-aggregated counters).
- Read queries (`GET /caregiver/{id}/stats`) are answered instantly from this pre-aggregated store — no heavy aggregation on every request.

**Trade-offs of this approach:**

| | Shared DB (current) | Event-driven |
|---|---|---|
| Consistency | Strong | Eventual |
| Coupling | Tight (shared schema) | Loose |
| Read performance | Aggregation on every request | Pre-aggregated, fast |
| Complexity | Low | Medium–High |
| Independent deployability | No | Yes |

---

### What else the FastAPI service could do

With the event-driven foundation in place, the service could naturally grow into a broader **reporting and scheduling microservice**:

- **Replace Celery Beat for `mark_missed_visits`** — FastAPI supports background tasks and is compatible with async schedulers (e.g. `APScheduler`). The periodic job that marks overdue visits as `Missed` could live here, publishing a `visit.marked_missed` event back to Django (or updating the shared DB, depending on the chosen coupling strategy). This removes the need for a dedicated Celery Beat container.
- **Real-time dashboard via WebSockets** — since the service already consumes status-change events, it could push live updates to connected front-end clients over a WebSocket connection, enabling a real-time caregiver dashboard without polling.
- **Reporting and analytics** — aggregated reports such as visit completion rates, the most frequently uncompleted duties, caregiver workload distribution, or daily/weekly visit counts. These queries are expensive on the transactional database but cheap on a pre-aggregated read model.
- **Notification service** — trigger email or push notifications when a visit is automatically marked as `Missed` or when a caregiver's unfinished workload exceeds a threshold.

---

## 4. What Could Have Been Done Better

### 4.1 Logging configuration

A `LOGGING` block was not added to `settings.py`. In production, structured logging (e.g. JSON format) with proper log levels, handlers, and rotation would be essential for observability.

### 4.2 Visit number format

The current implementation zero-pads to 4 digits (`0001`–`9999`), which is suitable for roughly 100 concurrent records. The exact throughput requirements were not specified, so this was a reasonable default. For higher-volume systems, a longer padding (e.g. 8 digits) or a different identifier strategy (UUID, ULID) would be more appropriate.

### 4.3 Docker setup is local-only

The provided `docker-compose.yml` is intentionally configured for **local development only**. It runs the Django development server (`manage.py runserver`), does not collect static files, and has no TLS termination, reverse proxy, or production-grade WSGI/ASGI server (e.g. Gunicorn + Nginx). A production deployment would require a separate `docker-compose.prod.yml` or a proper orchestration setup.

### 4.4 OpenAPI / Swagger documentation

`drf-spectacular` is already installed and configured, and the Swagger UI / ReDoc endpoints are available. However, more detailed schema annotations (response examples, error codes, field descriptions) could be added to each endpoint to make the API easier to consume and extend.

### 4.5 Soft delete strategy

The task required soft-delete for `Completed` visits and hard delete for all others. In practice, permanently deleting visit records (even non-completed ones) is risky — it removes audit trail. A better approach would be to either:
- **Never hard-delete** — keep all records and rely on status + `deleted_at` for filtering, or
- **Move deleted records to a separate history / archive table** — preserves data integrity while keeping the main table clean.

### 4.6 Request throttling / rate limiting

No throttling is configured on the API endpoints. Django REST Framework supports `DEFAULT_THROTTLE_CLASSES` out of the box. For a production system, rate limiting on write endpoints (e.g. `POST /visits/`) would help prevent abuse and unintentional load spikes.

### 4.7 Response caching for caregiver statistics

Redis is already present in the infrastructure as the Celery broker. The `caregiver-stats` endpoint is read-heavy and relatively expensive (aggregation query). Caching the result in Redis with a short TTL (e.g. 60 seconds) would significantly reduce database load at scale.

### 4.8 Visit overlap detection

There is no check to prevent a caregiver from being assigned to two visits with overlapping time windows. An overlap validation in the serializer (or a database-level constraint) would prevent scheduling conflicts and make the data more reliable.

### 4.9 Environment-specific settings

The project uses a single `settings.py` file for all environments. Splitting it into `base.py` / `local.py` / `production.py` would make it easier to manage environment-specific configuration (e.g. `DEBUG`, `ALLOWED_HOSTS`, static file storage, email backends) without risking accidental exposure of development settings in production.
