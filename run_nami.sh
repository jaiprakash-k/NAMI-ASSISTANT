#!/bin/bash

# Define colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}=== Nami Assistant Startup ===${NC}"

# Function to kill background processes on exit
cleanup() {
    echo -e "\n${RED}Shutting down Nami Assistant...${NC}"
    # Kill all child processes of this script
    pkill -P $$ 
    exit
}

# Trap INT (Ctrl+C) and TERM signals
trap cleanup SIGINT SIGTERM EXIT

# 1. Activate Virtual Environment
if [ -d "venv" ]; then
    echo -e "${GREEN}[+] Activating virtual environment...${NC}"
    source venv/bin/activate
    PYTHON_CMD="venv/bin/python"
else
    echo -e "${RED}[!] 'venv' directory not found. Please run 'python -m venv venv' and install requirements.${NC}"
    exit 1
fi

# 2. Start Background Servers
echo -e "${GREEN}[+] Starting background servers...${NC}"

# Start Desktop Server (Port 9100)
echo "  - Starting Desktop Server (Port 9100)..."
$PYTHON_CMD nami/desktop_server.py > desktop_server.log 2>&1 &

# Start Browser Server (Port 9200)
echo "  - Starting Browser Server (Port 9200)..."
$PYTHON_CMD nami/browser_server.py > browser_server.log 2>&1 &

# Start Bridge Server (Port 3000)
echo "  - Starting Bridge Server (Port 3000)..."
$PYTHON_CMD nami/bridge_server.py > bridge_server.log 2>&1 &

# Start MCP Server (Port 9000)
echo "  - Starting MCP Server (Port 9000)..."
$PYTHON_CMD nami/mcp_server.py > mcp_server.log 2>&1 &

# Start UI Server (Port 8000) - Moving out of main.py
echo "  - Starting UI Server (Port 8000)..."
$PYTHON_CMD nami/ui_server.py > ui_server.log 2>&1 &

# Wait for UI Server (Port 8000) specifically, as pywebview needs it immediately
echo -e "${BLUE}[.] Waiting for UI Server (Port 8000)...${NC}"
for i in {1..10}; do
    if lsof -i :8000 >/dev/null; then
        echo -e "${GREEN}[+] UI Server Ready!${NC}"
        break
    fi
    sleep 1
done

# 3. Start Main Application
echo -e "${GREEN}[+] Starting Nami Main Core...${NC}"
echo -e "${BLUE}    (Press Ctrl+C to stop)${NC}"

# Run main.py
$PYTHON_CMD nami/main.py
