#!/bin/bash
# PageWatch — Quick Setup
set -e

echo "Setting up PageWatch..."

cd "$(dirname "$0")"

# Create virtual environment
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo "Created virtual environment"
fi

# Activate and install deps
source venv/bin/activate
pip install -r requirements.txt --quiet

# Copy env if needed
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "Created .env from .env.example — edit it with your keys"
fi

echo ""
echo "Setup complete! Run the app with:"
echo "  cd ~/pagewatch && source venv/bin/activate && python run.py"
echo ""
echo "Then open http://localhost:8000"
