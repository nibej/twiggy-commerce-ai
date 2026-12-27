# Twiggy backend starter

## Windows setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Update `DATABASE_URL` in `.env` with the Supabase **Session pooler** connection string. Keep `.env` private; never commit it.

## Run API

```powershell
uvicorn app.main:app --reload
```

- API health: http://127.0.0.1:8000/health
- Database health: http://127.0.0.1:8000/health/db
- Swagger: http://127.0.0.1:8000/docs

## Seed catalogue

```powershell
python scripts/seed_catalog.py
```

The script imports the supplied CSV files and preserves their IDs. It is safe to rerun for the same catalogue IDs.

`Base.metadata.create_all()` is used only as a bootstrap convenience in this starter. We will move schema changes to Alembic migrations before deployment.
