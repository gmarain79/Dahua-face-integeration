#!/bin/bash

# Dahua Attendance Sync - Linux Setup Script
# This script prepares the environment and installs dependencies.

echo "--- Dahua Attendance Sync Linux Setup ---"

# 1. Update and install system dependencies
echo "[1/4] Installing system dependencies..."
sudo apt-get update
sudo apt-get install -y python3 python3-pip python3-venv sqlite3 libglib2.0-0

# 2. Create Virtual Environment
echo "[2/4] Setting up Python virtual environment..."
python3 -m venv venv
source venv/bin/activate

# 3. Install Python requirements
echo "[3/4] Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# 4. Set up library paths
echo "[4/4] Configuring SDK library paths..."
# We add the Libs/linux64 folder to the library path so the SDK can find its dependencies
export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:$(pwd)/NetSDK/Libs/linux64

echo ""
echo "--- Setup Complete ---"
echo "To run the service manually:"
echo "  source venv/bin/activate"
echo "  export LD_LIBRARY_PATH=\$LD_LIBRARY_PATH:\$(pwd)/NetSDK/Libs/linux64"
echo "  python dahua_auto_sync.py"
echo ""
echo "To install as a background service, please check README_LINUX.md"
