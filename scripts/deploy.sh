#!/bin/bash
# Deploy PageWatch to Fly.io
set -e

export PATH="$HOME/.fly/bin:$PATH"

cd "$(dirname "$0")/.."

APP_NAME="pagewatch-$(openssl rand -hex 3)"

echo "Deploying PageWatch as: $APP_NAME"

# Update fly.toml with unique app name
sed -i '' "s/app = \"pagewatch-app\"/app = \"$APP_NAME\"/" fly.toml

# Launch the app
flyctl launch --no-deploy --copy-config --name "$APP_NAME" --region ord --yes

# Create persistent volume for SQLite
flyctl volumes create pagewatch_data --region ord --size 1 --yes

# Set secrets
flyctl secrets set \
    SECRET_KEY="$(openssl rand -hex 32)" \
    DATABASE_URL="sqlite:////data/pagewatch.db" \
    APP_URL="https://$APP_NAME.fly.dev"

echo ""
echo "Ready to deploy. Run:"
echo "  export PATH=\"\$HOME/.fly/bin:\$PATH\""
echo "  cd ~/pagewatch && flyctl deploy"
echo ""
echo "Your app will be live at: https://$APP_NAME.fly.dev"
