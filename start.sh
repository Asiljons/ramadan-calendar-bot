#!/bin/bash
# Quick start script for Ramadan Calendar Bot

echo "🕌 Ramadan Calendar Bot - Quick Start"
echo ""

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is not installed. Please install Python 3.8+ first."
    exit 1
fi

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo "📥 Installing dependencies..."
pip install -r requirements.txt

# Check if .env exists
if [ ! -f ".env" ]; then
    echo ""
    echo "⚠️  .env file not found!"
    echo "Please create a .env file with:"
    echo "  BOT_TOKEN=your_bot_token"
    echo "  ADMIN_IDS=your_user_id"
    echo ""
    echo "You can copy .env.example to .env and edit it:"
    echo "  cp .env.example .env"
    echo ""
    read -p "Press Enter to continue anyway, or Ctrl+C to exit..."
fi

# Check if config is set
if [ -z "$BOT_TOKEN" ] && [ ! -f ".env" ]; then
    echo "⚠️  BOT_TOKEN not set. Please configure it in .env or config.py"
fi

echo ""
echo "🚀 Starting bot..."
echo ""
python bot.py
