# PortLev

Final project repository for **PortLev** (Software Engineering course, JCT).

## Structure

```text
PortLev/
├── frontend/
│   └── Dockerfile
├── backend/
│   └── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

## Setup & Run

1. Copy `.env.example` to `.env` and fill in your local environment values (never commit `.env`).
2. Run with Docker Compose:

```bash
docker compose up --build
```
