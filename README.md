# TermSpy

A web app that monitors pages for changes and alerts you when something updates. Built for tracking contracts, pricing pages, terms of service, or any webpage you care about.

## Features

- Monitor any URL for content changes
- Diff view showing exactly what changed
- Email alerts when a change is detected
- Contract/document tracking with version history
- Stripe-powered subscription billing
- User auth with per-account monitors

## Tech Stack

- **Backend:** FastAPI, SQLAlchemy, APScheduler
- **Frontend:** Jinja2 templates
- **Payments:** Stripe
- **Deployment:** Docker, Fly.io, Render

## Setup

```bash
git clone https://github.com/victormartin1313/termspy.git
cd termspy
pip install -r requirements.txt
cp .env.example .env  # fill in your values
python run.py
```

Open `http://localhost:8000`.

## Environment Variables

| Variable | Description |
|---|---|
| `SECRET_KEY` | Session secret |
| `DATABASE_URL` | SQLite or Postgres URL |
| `STRIPE_SECRET_KEY` | Stripe API key |
| `STRIPE_PRICE_ID` | Stripe subscription price ID |
| `STRIPE_WEBHOOK_SECRET` | Stripe webhook secret |
| `SMTP_HOST` / `SMTP_USER` / `SMTP_PASSWORD` | Email alert credentials |
| `APP_URL` | Public URL of your deployment |

## Deploy

```bash
fly launch
fly deploy
```
