#!/bin/bash

# Deployment script for production environment
set -e

echo "🚀 Starting production deployment..."

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Get the project root directory (parent of scripts)
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROD_DIR="$PROJECT_ROOT/infra/prod"

echo -e "${YELLOW}Project root: $PROJECT_ROOT${NC}"
echo -e "${YELLOW}Production directory: $PROD_DIR${NC}"

# Check if .env.prod exists
if [ ! -f "$PROD_DIR/.env.prod" ]; then
    echo -e "${RED}❌ Error: .env.prod file not found in $PROD_DIR${NC}"
    echo -e "${YELLOW}Please create .env.prod file before deploying${NC}"
    exit 1
fi

# Confirmation prompt for production
echo -e "${RED}⚠️  WARNING: You are about to deploy to PRODUCTION${NC}"
read -p "Are you sure you want to continue? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo -e "${YELLOW}Deployment cancelled.${NC}"
    exit 0
fi

# Navigate to production directory
cd "$PROD_DIR"

# Stop and remove existing containers
echo -e "${YELLOW}Stopping existing containers...${NC}"
docker-compose down || true

# Remove old images (optional, uncomment if you want to force rebuild)
# echo -e "${YELLOW}Removing old images...${NC}"
# docker rmi tyb-prod-management || true

# Build and start containers
echo -e "${YELLOW}Building and starting containers...${NC}"
docker-compose up -d --build

# Wait for container to be healthy
echo -e "${YELLOW}Waiting for container to be ready...${NC}"
sleep 5

# Check container status
if docker ps | grep -q "tyb-prod-management"; then
    echo -e "${GREEN}✅ Production deployment successful!${NC}"
    echo -e "${GREEN}Container is running on port 3009${NC}"
    echo -e "${YELLOW}View logs with: docker-compose -f $PROD_DIR/docker-compose.yml logs -f${NC}"
else
    echo -e "${RED}❌ Deployment failed! Container is not running.${NC}"
    echo -e "${YELLOW}Check logs with: docker-compose -f $PROD_DIR/docker-compose.yml logs${NC}"
    exit 1
fi

