import os
import secrets
import logging
from datetime import datetime
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import stripe
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Depends, Form, HTTPException, Header
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session

from database import init_db, get_db, User, Monitor, Snapshot, EmailCapture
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


@app.get("/google5226b3ad7c9f9a0e.html", response_class=HTMLResponse)
async def google_verify():
    return "google-site-verification: google5226b3ad7c9f9a0e.html"


@app.get("/sitemap.xml")
async def sitemap():
    urls = [
        "", "/login", "/register",
        "/blog/website-change-monitor",
        "/blog/price-drop-alerts",
        "/blog/monitor-competitor-website",
    ]
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url in urls:
        xml += f'  <url><loc>https://pagewatch-978b5f.fly.dev{url}</loc></url>\n'
    xml += '</urlset>'
    return Response(content=xml, media_type="application/xml")


@app.get("/robots.txt")
async def robots():
    return Response(
        content="User-agent: *\nAllow: /\nSitemap: https://pagewatch-978b5f.fly.dev/sitemap.xml\n",
        media_type="text/plain",
    )


@app.get("/blog/{slug}", response_class=HTMLResponse)
async def blog_post(slug: str, request: Request):
    db = next(get_db())
    user = get_current_user(request, db)
    db.close()
    posts = {
        "website-change-monitor": {
            "title": "How to Monitor Any Website for Changes in 2026",
            "description": "Track changes on any webpage automatically. Get email alerts when prices drop, content updates, or competitors change their sites.",
            "content": """
            <p>Keeping track of website changes manually is tedious and unreliable. Whether you're watching competitor pricing, waiting for a product restock, or tracking regulatory updates, you need an automated solution.</p>

            <h2>Why Monitor Websites?</h2>
            <p>Businesses and individuals monitor websites for many reasons:</p>
            <ul>
                <li><strong>Price tracking</strong> — Get notified when product prices drop on Amazon, Best Buy, or any retailer</li>
                <li><strong>Competitor intelligence</strong> — Know when competitors update their pricing, features, or messaging</li>
                <li><strong>Job hunting</strong> — Be first to see new job postings on company career pages</li>
                <li><strong>Regulatory compliance</strong> — Track government websites for policy or regulation changes</li>
                <li><strong>Stock availability</strong> — Get alerts when sold-out products come back in stock</li>
            </ul>

            <h2>How PageWatch Works</h2>
            <p>PageWatch makes website monitoring simple:</p>
            <ol>
                <li>Add any URL you want to monitor</li>
                <li>Choose how often to check — daily or hourly</li>
                <li>Optionally target a specific section with a CSS selector</li>
                <li>Get email alerts with a diff showing exactly what changed</li>
            </ol>
            <p>No code required. Set it up in 30 seconds.</p>

            <h2>Get Started Free</h2>
            <p>PageWatch offers a free tier with 3 monitors and daily checks. Upgrade to Pro for 50 monitors and hourly checks at just $9/month.</p>
            """,
        },
        "price-drop-alerts": {
            "title": "How to Get Price Drop Alerts for Any Product Online",
            "description": "Never miss a sale again. Set up automatic price drop notifications for any product on any website.",
            "content": """
            <p>Missing a price drop on a product you've been eyeing is frustrating. Price tracking tools solve this by monitoring product pages and alerting you when the price changes.</p>

            <h2>How Price Drop Alerts Work</h2>
            <p>Price monitoring tools periodically check product pages and compare the current content to the previous version. When a change is detected — like a price decrease — you get notified instantly via email.</p>

            <h2>Setting Up Price Alerts with PageWatch</h2>
            <ol>
                <li>Copy the URL of the product page you want to track</li>
                <li>Paste it into PageWatch and give it a name like "AirPods Pro Price"</li>
                <li>Optionally add a CSS selector like <code>.price</code> to focus only on the price element</li>
                <li>Choose hourly checks (Pro plan) for time-sensitive deals</li>
            </ol>
            <p>When the price changes, you'll get an email showing the exact difference.</p>

            <h2>Works on Any Website</h2>
            <p>Unlike browser extensions limited to Amazon, PageWatch works on <strong>any website</strong> — retailers, travel sites, marketplace listings, and more.</p>

            <h2>Start Tracking Prices</h2>
            <p>Sign up free at PageWatch and start monitoring up to 3 products. Upgrade to Pro for 50 monitors with hourly checks.</p>
            """,
        },
        "monitor-competitor-website": {
            "title": "How to Monitor Competitor Websites for Changes",
            "description": "Track competitor pricing, features, and content changes automatically. Stay ahead with real-time alerts.",
            "content": """
            <p>In competitive markets, knowing what your competitors are doing is essential. Manually checking their websites daily is not scalable. Automated monitoring tools solve this.</p>

            <h2>What to Monitor on Competitor Sites</h2>
            <ul>
                <li><strong>Pricing pages</strong> — Know immediately when competitors raise or lower prices</li>
                <li><strong>Feature pages</strong> — Track when new features are announced</li>
                <li><strong>Landing pages</strong> — See messaging and positioning changes</li>
                <li><strong>Blog/news</strong> — Stay on top of their content strategy</li>
                <li><strong>Job postings</strong> — Hiring patterns reveal strategic direction</li>
            </ul>

            <h2>Setting Up Competitor Monitoring</h2>
            <ol>
                <li>Identify 3-5 key competitor pages to watch</li>
                <li>Add each URL to PageWatch</li>
                <li>Use CSS selectors to target specific sections (e.g., <code>.pricing-table</code>)</li>
                <li>Set hourly checks to catch changes fast</li>
            </ol>

            <h2>Why PageWatch for Competitor Monitoring</h2>
            <p>PageWatch checks pages automatically, compares content, and emails you a diff when something changes. No manual checking needed. Monitor up to 50 competitor pages with Pro.</p>
            """,
        },
    }

    post = posts.get(slug)
    if not post:
        return RedirectResponse("/", status_code=303)

    return templates.TemplateResponse("blog.html", {
        "request": request,
        "user": user,
        "post": post,
    })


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
    ref_code = request.query_params.get("ref", "")
    user = User(email=email, referral_code=secrets.token_urlsafe(8))
    user.set_password(password)
    db.add(user)
    db.commit()
    db.refresh(user)

    # Credit the referrer
    if ref_code:
        referrer = db.query(User).filter(User.referral_code == ref_code).first()
        if referrer:
            user.referred_by = referrer.id
            referrer.referral_credits += 1
            db.commit()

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

# ── Referrals ─────────────────────────────────────────────────

@app.get("/referrals", response_class=HTMLResponse)
async def referrals_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    referral_count = db.query(User).filter(User.referred_by == user.id).count()
    referral_link = f"{APP_URL}/register?ref={user.referral_code}"

    return templates.TemplateResponse("referrals.html", {
        "request": request,
        "user": user,
        "referral_link": referral_link,
        "referral_count": referral_count,
    })


# ── Email Capture ─────────────────────────────────────────────

@app.post("/api/capture-email")
async def capture_email(request: Request, db: Session = Depends(get_db)):
    data = await request.json()
    email = data.get("email", "").lower().strip()
    source = data.get("source", "popup")
    if not email or "@" not in email:
        return {"error": "Invalid email"}
    existing = db.query(EmailCapture).filter(EmailCapture.email == email).first()
    if not existing:
        db.add(EmailCapture(email=email, source=source))
        db.commit()
    return {"status": "ok"}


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
