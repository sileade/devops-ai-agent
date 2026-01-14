#!/bin/bash
#
# DevOps AI Agent - Quick Install Script for Proxmox LXC / Debian
#
# This script installs the DevOps AI Agent on a Debian-based system.
# Designed for rapid deployment in Proxmox LXC containers.
#
# Usage:
#   curl -sSL https://raw.githubusercontent.com/sileade/devops-ai-agent/main/deploy/proxmox/install.sh | bash
#
# Or with options:
#   ./install.sh --with-ollama --openai-key YOUR_KEY
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Default values
INSTALL_DIR="/opt/devops-ai-agent"
WITH_OLLAMA=false
OPENAI_API_KEY=""
POSTGRES_PASSWORD=$(openssl rand -base64 32 | tr -dc 'a-zA-Z0-9' | head -c 24)

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --with-ollama)
            WITH_OLLAMA=true
            shift
            ;;
        --openai-key)
            OPENAI_API_KEY="$2"
            shift 2
            ;;
        --install-dir)
            INSTALL_DIR="$2"
            shift 2
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            exit 1
            ;;
    esac
done

echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║           DevOps AI Agent - Quick Install Script             ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Check if running as root
if [[ $EUID -ne 0 ]]; then
    echo -e "${RED}This script must be run as root${NC}"
    exit 1
fi

# Check if Debian-based
if ! command -v apt-get &> /dev/null; then
    echo -e "${RED}This script requires a Debian-based system${NC}"
    exit 1
fi

echo -e "${YELLOW}[1/7] Updating system packages...${NC}"
apt-get update -qq
apt-get upgrade -y -qq

echo -e "${YELLOW}[2/7] Installing dependencies...${NC}"
apt-get install -y -qq \
    curl \
    git \
    python3 \
    python3-pip \
    python3-venv \
    postgresql \
    redis-server \
    ca-certificates \
    gnupg \
    lsb-release

echo -e "${YELLOW}[3/7] Installing Docker...${NC}"
if ! command -v docker &> /dev/null; then
    curl -fsSL https://get.docker.com | sh
    systemctl enable docker
    systemctl start docker
fi

# Install Docker Compose
if ! command -v docker-compose &> /dev/null; then
    curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    chmod +x /usr/local/bin/docker-compose
fi

echo -e "${YELLOW}[4/7] Cloning DevOps AI Agent repository...${NC}"
if [[ -d "$INSTALL_DIR" ]]; then
    cd "$INSTALL_DIR"
    git pull
else
    git clone https://github.com/sileade/devops-ai-agent.git "$INSTALL_DIR"
    cd "$INSTALL_DIR"
fi

echo -e "${YELLOW}[5/7] Configuring environment...${NC}"
cat > "$INSTALL_DIR/.env" << EOF
# DevOps AI Agent Configuration
# Generated on $(date)

# LLM Configuration
LLM_PROVIDER=${WITH_OLLAMA:+ollama}${WITH_OLLAMA:-openai}
LLM_MODEL=${WITH_OLLAMA:+mistral}${WITH_OLLAMA:-gpt-4.1-mini}
OPENAI_API_KEY=${OPENAI_API_KEY}

# Database
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}

# Escalation
MAX_RETRIES=10
SLACK_ENABLED=false
TELEGRAM_ENABLED=false

# Agent
APP_BRANCH=main
LOG_LEVEL=INFO
EOF

echo -e "${YELLOW}[6/7] Starting services...${NC}"
cd "$INSTALL_DIR/deploy/docker"

if [[ "$WITH_OLLAMA" == true ]]; then
    docker-compose --profile local-llm up -d
else
    docker-compose up -d
fi

echo -e "${YELLOW}[7/7] Waiting for services to be ready...${NC}"
sleep 10

# Check if services are running
if docker-compose ps | grep -q "Up"; then
    echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║           Installation Complete!                             ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    echo -e "Agent API: ${GREEN}http://localhost:8080${NC}"
    echo -e "Configuration: ${YELLOW}${INSTALL_DIR}/.env${NC}"
    echo ""
    echo -e "To view logs: ${YELLOW}cd ${INSTALL_DIR}/deploy/docker && docker-compose logs -f${NC}"
    echo -e "To stop: ${YELLOW}cd ${INSTALL_DIR}/deploy/docker && docker-compose down${NC}"
    echo ""
    if [[ -z "$OPENAI_API_KEY" && "$WITH_OLLAMA" != true ]]; then
        echo -e "${YELLOW}⚠ Don't forget to set your OPENAI_API_KEY in ${INSTALL_DIR}/.env${NC}"
    fi
else
    echo -e "${RED}Some services failed to start. Check logs with:${NC}"
    echo -e "${YELLOW}cd ${INSTALL_DIR}/deploy/docker && docker-compose logs${NC}"
    exit 1
fi
