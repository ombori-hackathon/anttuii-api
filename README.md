# Anttuii API

Backend service for the Anttuii terminal app.

## Features

- Command completions with man page parsing
- Shell command indexing

## Requirements

- Python 3.11+
- PostgreSQL

## Setup

```bash
# Install dependencies
uv sync

# Run database
docker compose up -d

# Start server
uv run fastapi dev
```

## API Docs

- Swagger UI: http://localhost:8000/docs
- Health check: http://localhost:8000/health
