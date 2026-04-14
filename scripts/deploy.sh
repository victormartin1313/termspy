#!/bin/bash
# Deploy TermSpy to Fly.io
set -e

export PATH="$HOME/.fly/bin:$PATH"

cd "$(dirname "$0")/.."

APP_NAME="termspy"

echo "Deploying TermSpy as: $APP_NAME"

# Deploy
flyctl deploy --remote-only

echo ""
echo "Your app is live at: https://$APP_NAME.fly.dev"
