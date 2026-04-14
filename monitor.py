import hashlib
import difflib
import logging
import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta

import httpx
from bs4 import BeautifulSoup
from apscheduler.schedulers.background import BackgroundScheduler

from database import SessionLocal, Monitor, Snapshot, User

logger = logging.getLogger("termspy.monitor")

scheduler = BackgroundScheduler()


def fetch_page_content(url: str, css_selector: str = None) -> str:
    """Fetch a URL and return its text content."""
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; TermSpy/1.0; +https://termspy.com)"
    }
    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
    except Exception as e:
        logger.error(f"Failed to fetch {url}: {e}")
        raise

    soup = BeautifulSoup(resp.text, "html.parser")

    # Remove script, style, nav, footer — keep main content
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header"]):
        tag.decompose()

    if css_selector:
        selected = soup.select_one(css_selector)
        if selected:
            return selected.get_text(separator="\n", strip=True)

    return soup.get_text(separator="\n", strip=True)


def compute_hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def compute_diff(old_content: str, new_content: str) -> str:
    old_lines = old_content.splitlines(keepends=True)
    new_lines = new_content.splitlines(keepends=True)
    diff = difflib.unified_diff(old_lines, new_lines, fromfile="previous", tofile="current", lineterm="")
    return "\n".join(list(diff)[:200])  # cap diff size


def send_alert_email(to_email: str, monitor_name: str, url: str, diff_text: str):
    """Send change alert email via SMTP."""
    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    from_email = os.getenv("FROM_EMAIL", smtp_user)

    if not all([smtp_host, smtp_user, smtp_pass]):
        logger.warning(f"SMTP not configured — skipping email alert for {monitor_name}")
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"TermSpy: Terms changed on '{monitor_name}'"
    msg["From"] = from_email
    msg["To"] = to_email

    # Truncate diff for email
    diff_preview = diff_text[:2000] if diff_text else "Content changed (no diff available)"

    text_body = f"""Terms change detected!

Document: {monitor_name}
URL: {url}
Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}

Changes:
{diff_preview}

— TermSpy
"""

    html_body = f"""
<div style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 0 auto;">
    <h2 style="color: #f59e0b;">Terms Change Detected</h2>
    <p><strong>Document:</strong> {monitor_name}</p>
    <p><strong>URL:</strong> <a href="{url}">{url}</a></p>
    <p><strong>Time:</strong> {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}</p>
    <h3>Changes:</h3>
    <pre style="background: #f3f4f6; padding: 16px; border-radius: 8px; overflow-x: auto; font-size: 13px;">{diff_preview}</pre>
    <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 24px 0;">
    <p style="color: #6b7280; font-size: 13px;">— TermSpy</p>
</div>
"""

    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(from_email, to_email, msg.as_string())
        logger.info(f"Alert email sent to {to_email} for {monitor_name}")
    except Exception as e:
        logger.error(f"Failed to send email to {to_email}: {e}")


def send_contract_alert_email(to_email: str, contract_name: str, client_name: str,
                              diff_text: str, app_url: str, contract_id: int):
    """Send email alert when a client proposes contract changes."""
    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    from_email = os.getenv("FROM_EMAIL", smtp_user)

    if not all([smtp_host, smtp_user, smtp_pass]):
        logger.warning(f"SMTP not configured — skipping contract alert for {contract_name}")
        return

    client_display = client_name or "Your client"
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"TermSpy: {client_display} proposed changes to '{contract_name}'"
    msg["From"] = from_email
    msg["To"] = to_email

    diff_preview = diff_text[:2000] if diff_text else "Content changed (no diff available)"
    history_url = f"{app_url}/contracts/{contract_id}/history"

    text_body = f"""Contract edit proposed!

{client_display} has proposed changes to "{contract_name}".

Changes:
{diff_preview}

Review the full history: {history_url}

— TermSpy
"""

    html_body = f"""
<div style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 0 auto;">
    <h2 style="color: #f59e0b;">Contract Edit Proposed</h2>
    <p><strong>{client_display}</strong> has proposed changes to <strong>"{contract_name}"</strong>.</p>
    <p><strong>Time:</strong> {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}</p>
    <h3>Changes:</h3>
    <pre style="background: #f3f4f6; padding: 16px; border-radius: 8px; overflow-x: auto; font-size: 13px;">{diff_preview}</pre>
    <p style="margin-top: 16px;"><a href="{history_url}" style="color: #f59e0b; font-weight: 600;">View full history &rarr;</a></p>
    <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 24px 0;">
    <p style="color: #6b7280; font-size: 13px;">— TermSpy</p>
</div>
"""

    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(from_email, to_email, msg.as_string())
        logger.info(f"Contract alert sent to {to_email} for {contract_name}")
    except Exception as e:
        logger.error(f"Failed to send contract alert to {to_email}: {e}")


def check_monitor(monitor_id: int):
    """Check a single monitor for changes."""
    db = SessionLocal()
    try:
        monitor = db.query(Monitor).filter(Monitor.id == monitor_id).first()
        if not monitor or not monitor.is_active:
            return

        user = db.query(User).filter(User.id == monitor.user_id).first()
        if not user or not user.is_active:
            return

        # Enforce plan limits on check frequency
        if monitor.check_interval == "hourly" and user.plan == "free":
            monitor.check_interval = "daily"
            db.commit()

        try:
            content = fetch_page_content(monitor.url, monitor.css_selector)
        except Exception:
            return

        content_hash = compute_hash(content)
        monitor.last_checked_at = datetime.utcnow()

        # Get last snapshot
        last_snapshot = (
            db.query(Snapshot)
            .filter(Snapshot.monitor_id == monitor.id)
            .order_by(Snapshot.created_at.desc())
            .first()
        )

        has_changed = last_snapshot is None or last_snapshot.content_hash != content_hash
        diff_text = ""

        if has_changed and last_snapshot:
            diff_text = compute_diff(last_snapshot.content, content)
            monitor.last_changed_at = datetime.utcnow()

        # Save snapshot
        snapshot = Snapshot(
            monitor_id=monitor.id,
            content_hash=content_hash,
            content=content[:100_000],  # cap stored content
            diff=diff_text,
            has_changed=has_changed,
        )
        db.add(snapshot)
        db.commit()

        # Send alert if changed (skip first snapshot — that's the baseline)
        if has_changed and last_snapshot:
            send_alert_email(user.email, monitor.name, monitor.url, diff_text)

        logger.info(f"Checked monitor {monitor.id} ({monitor.name}) — changed={has_changed}")

    except Exception as e:
        logger.error(f"Error checking monitor {monitor_id}: {e}")
        db.rollback()
    finally:
        db.close()


def run_checks(interval: str):
    """Run all monitors matching the given interval."""
    db = SessionLocal()
    try:
        monitors = (
            db.query(Monitor)
            .filter(Monitor.is_active == True, Monitor.check_interval == interval)
            .all()
        )
        monitor_ids = [m.id for m in monitors]
    finally:
        db.close()

    logger.info(f"Running {interval} checks for {len(monitor_ids)} monitors")
    for mid in monitor_ids:
        check_monitor(mid)


def start_scheduler():
    """Start the background monitoring scheduler."""
    scheduler.add_job(run_checks, "interval", hours=1, args=["hourly"], id="hourly_check",
                      replace_existing=True, max_instances=1)
    scheduler.add_job(run_checks, "interval", hours=24, args=["daily"], id="daily_check",
                      replace_existing=True, max_instances=1)
    scheduler.start()
    logger.info("Monitor scheduler started")


def stop_scheduler():
    scheduler.shutdown(wait=False)
