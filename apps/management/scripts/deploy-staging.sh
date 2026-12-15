#!/bin/bash

# Deployment script for staging environment
set -e

echo "🚀 Starting staging deployment..."

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Get the project root directory (parent of scripts)
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGING_DIR="$PROJECT_ROOT/infra/staging"

echo -e "${YELLOW}Project root: $PROJECT_ROOT${NC}"
echo -e "${YELLOW}Staging directory: $STAGING_DIR${NC}"

# Check if .env.staging exists
if [ ! -f "$STAGING_DIR/.env.staging" ]; then
    echo -e "${RED}❌ Error: .env.staging file not found in $STAGING_DIR${NC}"
    echo -e "${YELLOW}Please create .env.staging file before deploying${NC}"
    exit 1
fi

# Navigate to staging directory
cd "$STAGING_DIR"

# Stop and remove existing containers
echo -e "${YELLOW}Stopping existing containers...${NC}"
docker-compose down || true

# Remove old images (optional, uncomment if you want to force rebuild)
# echo -e "${YELLOW}Removing old images...${NC}"
# docker rmi tyb-staging-management || true

# Build and start containers
echo -e "${YELLOW}Building and starting containers...${NC}"
docker-compose up -d --build

# Wait for container to be healthy
echo -e "${YELLOW}Waiting for container to be ready...${NC}"
sleep 5

# Check container status
if docker ps | grep -q "tyb-staging-management"; then
    echo -e "${GREEN}✅ Staging deployment successful!${NC}"
    echo -e "${GREEN}Container is running on port 5002${NC}"
    echo -e "${YELLOW}View logs with: docker-compose -f $STAGING_DIR/docker-compose.yml logs -f${NC}"
else
    echo -e "${RED}❌ Deployment failed! Container is not running.${NC}"
    echo -e "${YELLOW}Check logs with: docker-compose -f $STAGING_DIR/docker-compose.yml logs${NC}"
    exit 1
fi

