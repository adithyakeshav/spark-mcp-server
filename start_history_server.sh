#!/bin/bash

# Spark History Server Startup Script
# This script sets up and starts the Spark History Server for MCP testing

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}🚀 Starting Spark History Server Setup${NC}"
echo "==========================================="

# Configuration
SPARK_EVENT_LOG_DIR="/tmp/spark-events"
HISTORY_SERVER_PORT="18080"
HISTORY_SERVER_HOST="localhost"

# Create event log directory if it doesn't exist
echo -e "${YELLOW}📁 Setting up event log directory...${NC}"
mkdir -p "$SPARK_EVENT_LOG_DIR"
chmod 755 "$SPARK_EVENT_LOG_DIR"
echo -e "${GREEN}✅ Event log directory created: $SPARK_EVENT_LOG_DIR${NC}"

# Check if Spark is available
if ! command -v spark-class &> /dev/null; then
    echo -e "${RED}❌ Spark not found in PATH${NC}"
    echo "Please ensure Spark is installed and available in your PATH"
    echo "You can install Spark using:"
    echo "  - Homebrew: brew install apache-spark"
    echo "  - Download from: https://spark.apache.org/downloads.html"
    exit 1
fi

# Get Spark installation details
SPARK_VERSION=$(spark-submit --version 2>&1 | grep -o 'version [0-9]*\.[0-9]*\.[0-9]*' | head -1 | awk '{print $2}')
echo -e "${GREEN}✅ Found Spark version: $SPARK_VERSION${NC}"

# Check if History Server is already running
if lsof -Pi :$HISTORY_SERVER_PORT -sTCP:LISTEN -t >/dev/null; then
    echo -e "${YELLOW}⚠️  History Server already running on port $HISTORY_SERVER_PORT${NC}"
    echo "Stopping existing server..."
    pkill -f "org.apache.spark.deploy.history.HistoryServer" || true
    sleep 3
fi

# Create History Server configuration
echo -e "${YELLOW}⚙️  Configuring History Server...${NC}"

# Set Spark configuration for History Server
export SPARK_HISTORY_OPTS="
-Dspark.history.fs.logDirectory=$SPARK_EVENT_LOG_DIR
-Dspark.history.ui.port=$HISTORY_SERVER_PORT
-Dspark.history.retainedApplications=50
-Dspark.history.ui.maxApplications=50
-Dspark.history.store.maxDiskUsage=10g
-Dspark.history.cleaner.enabled=false
"

echo -e "${GREEN}✅ Configuration set:${NC}"
echo "   - Event log directory: $SPARK_EVENT_LOG_DIR"
echo "   - UI port: $HISTORY_SERVER_PORT"
echo "   - Max retained applications: 50"

# Function to cleanup on exit
cleanup() {
    echo -e "${YELLOW}🛑 Shutting down History Server...${NC}"
    pkill -f "org.apache.spark.deploy.history.HistoryServer" || true
    exit 0
}

# Set up signal handlers
trap cleanup SIGINT SIGTERM

# Start History Server
echo -e "${BLUE}🚀 Starting Spark History Server...${NC}"
echo "==========================================="

# Check if we have any event logs
if [ -z "$(ls -A $SPARK_EVENT_LOG_DIR 2>/dev/null)" ]; then
    echo -e "${YELLOW}⚠️  No event logs found in $SPARK_EVENT_LOG_DIR${NC}"
    echo "Run a Spark application first to generate event logs, then the History Server will show data."
fi

echo -e "${GREEN}🌐 History Server will be available at: http://$HISTORY_SERVER_HOST:$HISTORY_SERVER_PORT${NC}"
echo -e "${BLUE}📊 Starting server (press Ctrl+C to stop)...${NC}"
echo ""

# Start the History Server
spark-class org.apache.spark.deploy.history.HistoryServer \
    2>&1 | while read line; do
        # Add timestamps to output
        echo "[$(date +'%Y-%m-%d %H:%M:%S')] $line"
    done
