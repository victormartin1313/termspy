# Email Setup for PageWatch

## Option 1: Gmail (Fastest — 2 minutes)

1. Go to https://myaccount.google.com/apppasswords
2. Create an app password for "Mail"
3. Add to your `.env`:

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-gmail@gmail.com
SMTP_PASS=your-16-char-app-password
FROM_EMAIL=your-gmail@gmail.com
```

## Option 2: Resend (Better for production — free 100 emails/day)

1. Sign up at https://resend.com
2. Add and verify your domain
3. Get API key from dashboard
4. Use their SMTP:

```
SMTP_HOST=smtp.resend.com
SMTP_PORT=587
SMTP_USER=resend
SMTP_PASS=re_your_api_key
FROM_EMAIL=alerts@yourdomain.com
```

## Option 3: Mailgun (10,000 free emails/month)

1. Sign up at https://www.mailgun.com
2. Verify your domain
3. Use their SMTP credentials:

```
SMTP_HOST=smtp.mailgun.org
SMTP_PORT=587
SMTP_USER=postmaster@yourdomain.com
SMTP_PASS=your-mailgun-password
FROM_EMAIL=alerts@yourdomain.com
```

## Testing

After setting up, restart the app and add a monitor. When the page changes,
you should receive an email alert. Check your spam folder on first sends.
