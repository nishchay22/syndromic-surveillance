# Syndromic Surveillance System

Real-time health anomaly detection API built with **FastAPI**, **SQLAlchemy (async)**, **TimescaleDB/PostgreSQL**, and **PyTorch**.

## Architecture

```
┌──────────────┐   POST /ingest     ┌──────────────────┐
│  Data Source  │ ─────────────────► │    FastAPI App    │
│  (EHR / HL7) │                    │                  │
└──────────────┘                    │  ┌────────────┐  │      ┌──────────────────┐
                                    │  │  Ingest    │──│─────►│  TimescaleDB /   │
┌──────────────┐   GET /alerts      │  │  Router    │  │      │  PostgreSQL      │
│  Dashboard   │ ◄───────────────── │  ├────────────┤  │      │                  │
│  / Analyst   │                    │  │  Alerts    │──│─────►│  patient_encounters│
└──────────────┘                    │  │  Router    │  │      │  symptom_logs     │
                                    │  ├────────────┤  │      │  anomaly_alerts   │
                                    │  │  Detection │  │      └──────────────────┘
                                    │  │  Router    │  │
                                    │  └─────┬──────┘  │
                                    │        │         │
                                    │  ┌─────▼──────┐  │
                                    │  │  Anomaly   │  │  ← asyncio.Task
                                    │  │  Detector  │  │  ← PyTorch (threaded)
                                    │  │  (Z-score) │  │
                                    │  └────────────┘  │
                                    └──────────────────┘
```

## Project Structure

```
syndromic-surveillance/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application + lifespan
│   ├── config.py             # pydantic-settings configuration
│   ├── database.py           # Async SQLAlchemy engine + session factory
│   ├── dependencies.py       # FastAPI Depends() callables
│   ├── models.py             # ORM models (encounters, symptoms, alerts)
│   ├── schemas.py            # Pydantic request / response schemas
│   ├── routers/
│   │   ├── ingest.py         # POST /api/v1/ingest
│   │   ├── alerts.py         # GET  /api/v1/alerts
│   │   └── detection.py      # POST /api/v1/trigger-detection
│   └── services/
│       └── anomaly_detector.py  # PyTorch Z-score pipeline
├── scripts/
│   └── seed_data.py          # Mock data generator (30-day + spike)
├── requirements.txt
├── .env.example
└── README.md
```

## Quick Start

### 1. Prerequisites

- Python 3.11+
- PostgreSQL 14+ (or TimescaleDB)

### 2. Database Setup

```bash
createdb syndromic_surveillance
# Optional: enable TimescaleDB extension
psql -d syndromic_surveillance -c "CREATE EXTENSION IF NOT EXISTS timescaledb;"
```

### 3. Install Dependencies

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 4. Configure Environment

```bash
cp .env.example .env
# Edit .env with your database credentials
```

### 5. Seed Mock Data

```bash
python -m scripts.seed_data
```

### 6. Run the API

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Visit **http://localhost:8000/docs** for the interactive Swagger UI.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/ingest` | Batch-insert patient encounters + symptoms |
| `GET` | `/api/v1/alerts` | List anomaly alerts (filterable by location) |
| `POST` | `/api/v1/trigger-detection` | Trigger background anomaly detection |
| `GET` | `/health` | Liveness probe |

### Example: Ingest Data

```bash
curl -X POST http://localhost:8000/api/v1/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "encounters": [
      {
        "location_id": "HOSP-NYC-001",
        "patient_age": 34,
        "symptoms": [
          {"symptom_code": "R50.9", "severity_score": 7.5},
          {"symptom_code": "R05",   "severity_score": 5.0}
        ]
      }
    ]
  }'
```

### Example: Trigger Detection

```bash
curl -X POST http://localhost:8000/api/v1/trigger-detection
```

### Example: Query Alerts

```bash
curl "http://localhost:8000/api/v1/alerts?location_id=HOSP-NYC-001&limit=10"
```

## Anomaly Detection

The detector uses a **rolling-window Z-score** approach:

1. Fetches the last *N* days of per-symptom daily counts for each location.
2. Computes baseline mean (μ) and standard deviation (σ) over the look-back window.
3. Calculates **Z = (today − μ) / σ** using PyTorch tensors.
4. If **Z > 2.5** (configurable), an `AnomalyAlert` is persisted.

The PyTorch computation runs in a **thread-pool executor** (`asyncio.to_thread`) to avoid blocking the async event loop.

## Configuration

All settings are env-driven (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://...` | Async connection string |
| `ANOMALY_Z_THRESHOLD` | `2.5` | Z-score threshold for alerts |
| `ANOMALY_LOOKBACK_DAYS` | `7` | Rolling baseline window |
| `DEBUG` | `false` | Enable verbose SQL logging |

## License

MIT
