import os
import secrets
import logging
from datetime import datetime
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import stripe
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Depends, Form, HTTPException, Header
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session

from database import init_db, get_db, User, Monitor, Snapshot
from monitor import start_scheduler, stop_scheduler, check_monitor

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("pagewatch")

stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_PRICE_ID = os.getenv("STRIPE_PRICE_ID", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
APP_URL = os.getenv("APP_URL", "http://localhost:8000")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="PageWatch", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", secrets.token_hex(32)))
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# ── Auth helpers ──────────────────────────────────────────────

def get_current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.query(User).filter(User.id == user_id).first()


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


def is_valid_url(url: str) -> bool:
    try:
        result = urlparse(url)
        return all([result.scheme in ("http", "https"), result.netloc])
    except Exception:
        return False


# ── Public pages ──────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
async def landing(request: Request):
    db = next(get_db())
    user = get_current_user(request, db)
    db.close()
    return templates.TemplateResponse("index.html", {"request": request, "user": user})


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/login")
async def login(request: Request, email: str = Form(...), password: str = Form(...),
                db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email.lower().strip()).first()
    if not user or not user.check_password(password):
        return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid email or password"})
    request.session["user_id"] = user.id
    return RedirectResponse("/dashboard", status_code=303)


@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request, "error": None})


@app.post("/register")
async def register(request: Request, email: str = Form(...), password: str = Form(...),
                   db: Session = Depends(get_db)):
    email = email.lower().strip()
    if len(password) < 8:
        return templates.TemplateResponse("register.html",
                                          {"request": request, "error": "Password must be at least 8 characters"})
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return templates.TemplateResponse("register.html",
                                          {"request": request, "error": "Email already registered"})
    user = User(email=email)
    user.set_password(password)
    db.add(user)
    db.commit()
    db.refresh(user)
    request.session["user_id"] = user.id
    return RedirectResponse("/dashboard", status_code=303)


@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


# ── Dashboard ─────────────────────────────────────────────────

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    monitors = db.query(Monitor).filter(Monitor.user_id == user.id).order_by(Monitor.created_at.desc()).all()

    # Get latest snapshot for each monitor
    monitor_data = []
    for m in monitors:
        last_snapshot = (
            db.query(Snapshot)
            .filter(Snapshot.monitor_id == m.id)
            .order_by(Snapshot.created_at.desc())
            .first()
        )
        recent_changes = (
            db.query(Snapshot)
            .filter(Snapshot.monitor_id == m.id, Snapshot.has_changed == True)
            .count()
        )
        monitor_data.append({
            "monitor": m,
            "last_snapshot": last_snapshot,
            "change_count": recent_changes,
        })

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "monitors": monitor_data,
    })


# ── Monitor CRUD ──────────────────────────────────────────────

@app.post("/monitors/add")
async def add_monitor(request: Request, url: str = Form(...), name: str = Form(...),
                      check_interval: str = Form("daily"), css_selector: str = Form(""),
                      db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    if not is_valid_url(url):
        return RedirectResponse("/dashboard?error=Invalid+URL", status_code=303)

    # Check plan limits
    monitor_count = db.query(Monitor).filter(Monitor.user_id == user.id).count()
    if monitor_count >= user.monitor_limit:
        return RedirectResponse("/dashboard?error=Monitor+limit+reached.+Upgrade+to+Pro!", status_code=303)

    # Free users can't use hourly
    if check_interval == "hourly" and user.plan == "free":
        check_interval = "daily"

    monitor = Monitor(
        user_id=user.id,
        url=url.strip(),
        name=name.strip() or urlparse(url).netloc,
        check_interval=check_interval,
        css_selector=css_selector.strip() or None,
    )
    db.add(monitor)
    db.commit()

    # Do an immediate first check in background
    check_monitor(monitor.id)

    return RedirectResponse("/dashboard", status_code=303)


@app.post("/monitors/{monitor_id}/delete")
async def delete_monitor(monitor_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    monitor = db.query(Monitor).filter(Monitor.id == monitor_id, Monitor.user_id == user.id).first()
    if monitor:
        db.delete(monitor)
        db.commit()
    return RedirectResponse("/dashboard", status_code=303)


@app.post("/monitors/{monitor_id}/toggle")
async def toggle_monitor(monitor_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    monitor = db.query(Monitor).filter(Monitor.id == monitor_id, Monitor.user_id == user.id).first()
    if monitor:
        monitor.is_active = not monitor.is_active
        db.commit()
    return RedirectResponse("/dashboard", status_code=303)


@app.post("/monitors/{monitor_id}/check")
async def check_now(monitor_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    monitor = db.query(Monitor).filter(Monitor.id == monitor_id, Monitor.user_id == user.id).first()
    if monitor:
        check_monitor(monitor.id)
    return RedirectResponse("/dashboard", status_code=303)


@app.get("/monitors/{monitor_id}/history", response_class=HTMLResponse)
async def monitor_history(monitor_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    monitor = db.query(Monitor).filter(Monitor.id == monitor_id, Monitor.user_id == user.id).first()
    if not monitor:
        return RedirectResponse("/dashboard", status_code=303)

    snapshots = (
        db.query(Snapshot)
        .filter(Snapshot.monitor_id == monitor.id)
        .order_by(Snapshot.created_at.desc())
        .limit(50)
        .all()
    )

    return templates.TemplateResponse("history.html", {
        "request": request,
        "user": user,
        "monitor": monitor,
        "snapshots": snapshots,
    })


# ── Stripe Billing ────────────────────────────────────────────

@app.get("/billing/checkout")
async def create_checkout(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    if not stripe.api_key or not STRIPE_PRICE_ID:
        return RedirectResponse("/dashboard?error=Billing+not+configured", status_code=303)

    try:
        checkout_session = stripe.checkout.Session.create(
            customer_email=user.email,
            payment_method_types=["card"],
            line_items=[{"price": STRIPE_PRICE_ID, "quantity": 1}],
            mode="subscription",
            success_url=f"{APP_URL}/billing/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{APP_URL}/dashboard",
            metadata={"user_id": str(user.id)},
        )
        return RedirectResponse(checkout_session.url, status_code=303)
    except Exception as e:
        logger.error(f"Stripe checkout error: {e}")
        return RedirectResponse("/dashboard?error=Billing+error", status_code=303)


@app.get("/billing/success")
async def billing_success(request: Request, session_id: str, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    try:
        session = stripe.checkout.Session.retrieve(session_id)
        user.stripe_customer_id = session.customer
        user.stripe_subscription_id = session.subscription
        user.plan = "pro"
        db.commit()
    except Exception as e:
        logger.error(f"Error processing billing success: {e}")

    return RedirectResponse("/dashboard?success=Welcome+to+Pro!", status_code=303)


@app.post("/billing/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")

    try:
        event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid webhook")

    if event["type"] == "customer.subscription.deleted":
        sub_id = event["data"]["object"]["id"]
        user = db.query(User).filter(User.stripe_subscription_id == sub_id).first()
        if user:
            user.plan = "free"
            user.stripe_subscription_id = None
            db.commit()
            logger.info(f"User {user.email} downgraded to free")

    return {"status": "ok"}


@app.get("/billing/portal")
async def billing_portal(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or not user.stripe_customer_id:
        return RedirectResponse("/dashboard", status_code=303)

    try:
        session = stripe.billing_portal.Session.create(
            customer=user.stripe_customer_id,
            return_url=f"{APP_URL}/dashboard",
        )
        return RedirectResponse(session.url, status_code=303)
    except Exception as e:
        logger.error(f"Stripe portal error: {e}")
        return RedirectResponse("/dashboard", status_code=303)
