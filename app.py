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

from database import init_db, get_db, User, Monitor, Snapshot, EmailCapture, Contract, ContractVersion
from monitor import start_scheduler, stop_scheduler, check_monitor, compute_diff, compute_hash, send_contract_alert_email

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("termspy")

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


app = FastAPI(title="TermSpy", lifespan=lifespan)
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
        "/blog/track-tos-changes",
        "/blog/privacy-policy-monitor",
        "/blog/vendor-compliance-tracking",
    ]
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url in urls:
        xml += f'  <url><loc>https://termspy.fly.dev{url}</loc></url>\n'
    xml += '</urlset>'
    return Response(content=xml, media_type="application/xml")


@app.get("/robots.txt")
async def robots():
    return Response(
        content="User-agent: *\nAllow: /\nSitemap: https://termspy.fly.dev/sitemap.xml\n",
        media_type="text/plain",
    )


@app.get("/blog/{slug}", response_class=HTMLResponse)
async def blog_post(slug: str, request: Request):
    db = next(get_db())
    user = get_current_user(request, db)
    db.close()
    posts = {
        "track-tos-changes": {
            "title": "How to Track Terms of Service Changes Automatically in 2026",
            "description": "Monitor Terms of Service and legal documents for changes. Get instant alerts when companies update their terms without telling you.",
            "content": """
            <p>Every app and service you use has a Terms of Service agreement. Most people accept it once and never look at it again. But companies update these terms regularly — often without any notification.</p>

            <h2>Why TOS Changes Matter</h2>
            <p>When a company changes its Terms of Service, it can have real consequences:</p>
            <ul>
                <li><strong>Data usage</strong> — Companies can expand how they collect, share, or sell your data</li>
                <li><strong>Arbitration clauses</strong> — Your right to sue can be quietly removed</li>
                <li><strong>Price changes</strong> — Subscription terms, refund policies, and fees can shift</li>
                <li><strong>Content rights</strong> — Platforms can claim broader rights over your content</li>
                <li><strong>Service limitations</strong> — Features you rely on can be removed or restricted</li>
            </ul>

            <h2>How TermSpy Works</h2>
            <p>TermSpy automates the entire monitoring process:</p>
            <ol>
                <li>Add the URL of any Terms of Service or Privacy Policy page</li>
                <li>Choose how often to check — daily or hourly</li>
                <li>Optionally target a specific section with a CSS selector</li>
                <li>Get email alerts with a line-by-line diff showing exactly what changed</li>
            </ol>
            <p>No legal expertise required. If a word changes, you'll know.</p>

            <h2>Start Watching for Free</h2>
            <p>TermSpy offers a free tier — monitor 3 documents with daily checks. Upgrade to Pro for 50 documents and hourly checks at just $9/month.</p>
            """,
        },
        "privacy-policy-monitor": {
            "title": "Why You Should Monitor Privacy Policies (And How To Do It)",
            "description": "Companies change privacy policies more often than you think. Learn how to automatically track privacy policy changes.",
            "content": """
            <p>Privacy policies are living documents. Major tech companies update theirs multiple times per year. Each update can introduce new data collection practices, sharing arrangements, or tracking methods.</p>

            <h2>How Often Do Privacy Policies Change?</h2>
            <p>Research shows that major tech companies update their privacy policies 2-4 times per year on average. Some changes are cosmetic, but others fundamentally alter how your data is handled:</p>
            <ul>
                <li><strong>Meta/Facebook</strong> — Regularly expands data sharing with advertisers</li>
                <li><strong>Google</strong> — Frequently updates how data flows between its services</li>
                <li><strong>OpenAI</strong> — Has changed its data training policies multiple times</li>
                <li><strong>Amazon</strong> — Updates Alexa and Ring privacy terms regularly</li>
            </ul>

            <h2>Who Needs to Monitor Privacy Policies?</h2>
            <ul>
                <li><strong>Compliance teams</strong> — GDPR, CCPA, and HIPAA require knowing your vendors' data practices</li>
                <li><strong>Privacy advocates</strong> — Hold companies accountable for expanding data collection</li>
                <li><strong>Journalists</strong> — Break stories about sneaky policy changes</li>
                <li><strong>Parents</strong> — Track changes to apps your children use</li>
                <li><strong>Legal teams</strong> — Stay ahead of liability and contract changes</li>
            </ul>

            <h2>Automate It With TermSpy</h2>
            <p>Instead of manually re-reading privacy policies, let TermSpy do it. Add any privacy policy URL and get an email diff whenever something changes. It's like version control for legal documents.</p>
            """,
        },
        "vendor-compliance-tracking": {
            "title": "How to Track Vendor Terms for Compliance (SOC 2, GDPR, HIPAA)",
            "description": "If your business uses SaaS tools, you need to know when their terms change. Here's how to automate vendor compliance tracking.",
            "content": """
            <p>If your company is SOC 2 certified, GDPR-compliant, or handles healthcare data under HIPAA, you have a responsibility to monitor your vendors' terms and data practices.</p>

            <h2>Why Vendor Terms Matter for Compliance</h2>
            <p>Regulatory frameworks require you to understand how your data processors handle data. When a vendor changes their terms, it can affect your compliance posture:</p>
            <ul>
                <li><strong>GDPR Article 28</strong> — Requires data processing agreements to be up-to-date</li>
                <li><strong>SOC 2 vendor management</strong> — Annual vendor reviews may miss mid-year changes</li>
                <li><strong>HIPAA BAAs</strong> — Business Associate Agreements need to reflect current practices</li>
                <li><strong>CCPA/CPRA</strong> — Service provider terms must align with consumer rights obligations</li>
            </ul>

            <h2>Setting Up Vendor Monitoring With TermSpy</h2>
            <ol>
                <li>List the SaaS vendors your business depends on</li>
                <li>Find their Terms of Service and Privacy Policy URLs</li>
                <li>Add each URL to TermSpy</li>
                <li>Set daily checks to catch changes quickly</li>
            </ol>

            <h2>Why TermSpy for Compliance Teams</h2>
            <p>TermSpy checks documents automatically, compares every word, and emails you a line-by-line diff when something changes. No manual review needed. Monitor up to 50 vendor documents with Pro at $9/month — far cheaper than a compliance gap.</p>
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

    # Get contracts
    contracts = db.query(Contract).filter(Contract.user_id == user.id).order_by(Contract.created_at.desc()).all()
    contract_data = []
    for c in contracts:
        version_count = db.query(ContractVersion).filter(ContractVersion.contract_id == c.id).count()
        latest_version = (
            db.query(ContractVersion)
            .filter(ContractVersion.contract_id == c.id)
            .order_by(ContractVersion.created_at.desc())
            .first()
        )
        contract_data.append({
            "contract": c,
            "version_count": version_count,
            "latest_version": latest_version,
            "share_url": f"{APP_URL}/c/{c.share_token}",
        })

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "monitors": monitor_data,
        "contracts": contract_data,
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
        return RedirectResponse("/dashboard?error=Document+limit+reached.+Upgrade+to+Pro!", status_code=303)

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


# ── Contract Tracker ──────────────────────────────────────────

@app.get("/contracts", response_class=HTMLResponse)
async def contracts_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse("/dashboard", status_code=303)


@app.post("/contracts/add")
async def add_contract(request: Request, name: str = Form(...), client_name: str = Form(""),
                       client_email: str = Form(""), content: str = Form(...),
                       db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    # Contracts require Pro
    if user.plan != "pro":
        return RedirectResponse("/dashboard?error=Contract+tracking+requires+Pro.+Upgrade+to+unlock!", status_code=303)

    # Limit contracts to 50 for Pro users
    contract_count = db.query(Contract).filter(Contract.user_id == user.id).count()
    if contract_count >= 50:
        return RedirectResponse("/dashboard?error=Contract+limit+reached", status_code=303)

    contract = Contract(
        user_id=user.id,
        name=name.strip(),
        client_name=client_name.strip() or None,
        client_email=client_email.strip() or None,
        share_token=secrets.token_urlsafe(16),
    )
    db.add(contract)
    db.flush()

    content_text = content.strip()
    version = ContractVersion(
        contract_id=contract.id,
        content=content_text[:200_000],
        content_hash=compute_hash(content_text),
        author="lawyer",
    )
    db.add(version)
    db.commit()

    return RedirectResponse("/dashboard", status_code=303)


@app.get("/contracts/{contract_id}/history", response_class=HTMLResponse)
async def contract_history(contract_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    contract = db.query(Contract).filter(Contract.id == contract_id, Contract.user_id == user.id).first()
    if not contract:
        return RedirectResponse("/dashboard", status_code=303)

    versions = (
        db.query(ContractVersion)
        .filter(ContractVersion.contract_id == contract.id)
        .order_by(ContractVersion.created_at.desc())
        .limit(50)
        .all()
    )

    share_url = f"{APP_URL}/c/{contract.share_token}"

    return templates.TemplateResponse("contract_history.html", {
        "request": request,
        "user": user,
        "contract": contract,
        "versions": versions,
        "share_url": share_url,
    })


@app.post("/contracts/{contract_id}/update")
async def update_contract(contract_id: int, request: Request, content: str = Form(...),
                          note: str = Form(""), db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    contract = db.query(Contract).filter(Contract.id == contract_id, Contract.user_id == user.id).first()
    if not contract:
        return RedirectResponse("/dashboard", status_code=303)

    content_text = content.strip()
    content_hash = compute_hash(content_text)

    # Get previous version for diff
    prev = (
        db.query(ContractVersion)
        .filter(ContractVersion.contract_id == contract.id)
        .order_by(ContractVersion.created_at.desc())
        .first()
    )

    diff_text = ""
    if prev and prev.content_hash != content_hash:
        diff_text = compute_diff(prev.content, content_text)

    version = ContractVersion(
        contract_id=contract.id,
        content=content_text[:200_000],
        content_hash=content_hash,
        diff=diff_text,
        author="lawyer",
        note=note.strip() or None,
    )
    db.add(version)
    db.commit()

    return RedirectResponse(f"/contracts/{contract_id}/history", status_code=303)


@app.post("/contracts/{contract_id}/delete")
async def delete_contract(contract_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    contract = db.query(Contract).filter(Contract.id == contract_id, Contract.user_id == user.id).first()
    if contract:
        db.delete(contract)
        db.commit()
    return RedirectResponse("/dashboard", status_code=303)


@app.get("/c/{share_token}", response_class=HTMLResponse)
async def contract_share_view(share_token: str, request: Request, db: Session = Depends(get_db)):
    contract = db.query(Contract).filter(Contract.share_token == share_token, Contract.is_active == True).first()
    if not contract:
        return templates.TemplateResponse("contract_share.html", {
            "request": request,
            "contract": None,
            "version": None,
            "submitted": False,
        })

    latest = (
        db.query(ContractVersion)
        .filter(ContractVersion.contract_id == contract.id)
        .order_by(ContractVersion.created_at.desc())
        .first()
    )

    return templates.TemplateResponse("contract_share.html", {
        "request": request,
        "contract": contract,
        "version": latest,
        "submitted": False,
    })


@app.post("/c/{share_token}")
async def contract_share_submit(share_token: str, request: Request, content: str = Form(...),
                                note: str = Form(""), db: Session = Depends(get_db)):
    contract = db.query(Contract).filter(Contract.share_token == share_token, Contract.is_active == True).first()
    if not contract:
        return templates.TemplateResponse("contract_share.html", {
            "request": request,
            "contract": None,
            "version": None,
            "submitted": False,
        })

    content_text = content.strip()
    content_hash = compute_hash(content_text)

    # Get previous version for diff
    prev = (
        db.query(ContractVersion)
        .filter(ContractVersion.contract_id == contract.id)
        .order_by(ContractVersion.created_at.desc())
        .first()
    )

    diff_text = ""
    if prev and prev.content_hash != content_hash:
        diff_text = compute_diff(prev.content, content_text)
    elif prev and prev.content_hash == content_hash:
        # No changes — still show success but don't create duplicate version
        return templates.TemplateResponse("contract_share.html", {
            "request": request,
            "contract": contract,
            "version": prev,
            "submitted": True,
        })

    version = ContractVersion(
        contract_id=contract.id,
        content=content_text[:200_000],
        content_hash=content_hash,
        diff=diff_text,
        author="client",
        note=note.strip() or None,
    )
    db.add(version)
    db.commit()

    # Send email alert to the lawyer
    lawyer = db.query(User).filter(User.id == contract.user_id).first()
    if lawyer:
        send_contract_alert_email(
            to_email=lawyer.email,
            contract_name=contract.name,
            client_name=contract.client_name or "Your client",
            diff_text=diff_text,
            app_url=APP_URL,
            contract_id=contract.id,
        )

    return templates.TemplateResponse("contract_share.html", {
        "request": request,
        "contract": contract,
        "version": version,
        "submitted": True,
    })
