# How to Run - Step by Step Guide (WSL Ubuntu + Docker)

## Prerequisites

### 1. Install WSL2 with Ubuntu
If you haven't already:
```bash
# In Windows PowerShell (Admin)
wsl --install -d Ubuntu
```
Restart your PC if prompted, then set up your Ubuntu username/password.

### 2. Install Docker Desktop
1. Download Docker Desktop from https://www.docker.com/products/docker-desktop/
2. Install it on Windows
3. Open Docker Desktop → Settings → General → Check **"Use the WSL 2 based engine"**
4. Go to Settings → Resources → WSL Integration → Enable for your Ubuntu distro
5. Click "Apply & Restart"

### 3. Verify Docker in WSL
Open your WSL Ubuntu terminal:
```bash
docker --version
# Expected: Docker version 24.x or higher

docker-compose --version
# Expected: Docker Compose version v2.x or higher

# If docker-compose is not found, try:
docker compose version
```

> **Note:** If `docker-compose` doesn't work, use `docker compose` (with a space) instead throughout this guide.

---

## Step 1: Extract the Project

```bash
# Navigate to your preferred directory
cd ~

# If you have the ZIP file, unzip it:
unzip leave-management-system.zip

# Navigate into the project
cd leave-management-system
```

Verify the folder structure:
```bash
ls -la
# You should see:
# api-gateway/
# auth-service/
# leave-service/
# notification-service/
# docker-compose.yml
# leave-management-api.postman_collection.json
# README.md
# HOW_TO_RUN.md
```

---

## Step 2: Build and Start All Services

```bash
# Build all Docker images and start containers
docker-compose up --build -d
```

This will:
1. Pull base images (postgres:15, rabbitmq:3-management, consul:1.15, python:3.11-slim)
2. Build Docker images for all 4 microservices
3. Start all containers in the correct order (with health checks)

**First run may take 3-5 minutes** to pull images and build.

---

## Step 3: Verify All Services Are Running

```bash
# Check container status
docker-compose ps
```

All containers should show **"Up"** or **"Up (healthy)"**:
```
NAME                  STATUS
consul                Up
rabbitmq              Up (healthy)
postgres-auth         Up (healthy)
postgres-leave        Up (healthy)
auth-service          Up
leave-service         Up
notification-service  Up
api-gateway           Up
```

### Check health endpoints:
```bash
# API Gateway
curl http://localhost:8000/health

# Auth Service
curl http://localhost:8001/health

# Leave Service
curl http://localhost:8002/health

# Notification Service
curl http://localhost:8003/health
```

### Check Consul UI:
Open in browser: **http://localhost:8500**
You should see all 4 services registered.

### Check RabbitMQ Management:
Open in browser: **http://localhost:15672**
Login: `guest` / `guest`

---

## Step 4: Test the Full Flow

### 4.1 Login as Employee

```bash
# Login as employee1
curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "employee1@company.com", "password": "Employee@123"}' | python3 -m json.tool
```

**Copy the `access_token` from the response.** You'll use it in subsequent requests.

```bash
# Set it as a variable for convenience
export EMP_TOKEN="<paste_your_token_here>"
```

### 4.2 Check Leave Balance

```bash
curl -s http://localhost:8000/api/balance \
  -H "Authorization: Bearer $EMP_TOKEN" | python3 -m json.tool
```

Expected: 3 leave types with full balances (Casual: 12, Sick: 10, Privilege: 15)

### 4.3 Apply for Leave

```bash
curl -s -X POST http://localhost:8000/api/leaves/apply \
  -H "Authorization: Bearer $EMP_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "leave_type": "casual",
    "start_date": "2026-06-15",
    "end_date": "2026-06-17",
    "reason": "Family function",
    "reporting_manager_id": "mgr-001"
  }' | python3 -m json.tool
```

**Copy the leave `id` from the response.**

```bash
export LEAVE_ID="<paste_leave_id_here>"
```

### 4.4 Login as Manager

```bash
curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "manager1@company.com", "password": "Manager@123"}' | python3 -m json.tool
```

```bash
export MGR_TOKEN="<paste_manager_token_here>"
```

### 4.5 View Team Leave Requests

```bash
curl -s http://localhost:8000/api/leaves/team \
  -H "Authorization: Bearer $MGR_TOKEN" | python3 -m json.tool
```

### 4.6 Approve the Leave

```bash
curl -s -X PUT "http://localhost:8000/api/leaves/$LEAVE_ID/review" \
  -H "Authorization: Bearer $MGR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"action": "approve", "comments": "Approved. Enjoy!"}' | python3 -m json.tool
```

### 4.7 Check Updated Balance (Employee)

```bash
curl -s http://localhost:8000/api/balance \
  -H "Authorization: Bearer $EMP_TOKEN" | python3 -m json.tool
```

Casual leave should now show: used=3, remaining=9

### 4.8 View Leave History (Employee)

```bash
curl -s "http://localhost:8000/api/leaves/history?page=1&page_size=10" \
  -H "Authorization: Bearer $EMP_TOKEN" | python3 -m json.tool
```

### 4.9 Test Rejection Flow

```bash
# Apply another leave
curl -s -X POST http://localhost:8000/api/leaves/apply \
  -H "Authorization: Bearer $EMP_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "leave_type": "sick",
    "start_date": "2026-06-20",
    "end_date": "2026-06-20",
    "reason": "Doctor appointment",
    "reporting_manager_id": "mgr-001"
  }' | python3 -m json.tool

# Copy the new leave_id and reject it
export LEAVE_ID2="<paste_new_leave_id>"

curl -s -X PUT "http://localhost:8000/api/leaves/$LEAVE_ID2/review" \
  -H "Authorization: Bearer $MGR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"action": "reject", "comments": "Critical deadline, please reschedule"}' | python3 -m json.tool
```

### 4.10 Test Failure Scenarios

```bash
# Test invalid credentials
curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "wrong@email.com", "password": "wrong"}' | python3 -m json.tool
# Expected: 401 Invalid email or password

# Test without auth token
curl -s http://localhost:8000/api/balance | python3 -m json.tool
# Expected: 401 Missing or invalid Authorization header

# Test manager trying to apply leave
curl -s -X POST http://localhost:8000/api/leaves/apply \
  -H "Authorization: Bearer $MGR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "leave_type": "casual",
    "start_date": "2026-07-01",
    "end_date": "2026-07-01",
    "reason": "Test",
    "reporting_manager_id": "mgr-001"
  }' | python3 -m json.tool
# Expected: 403 Only employees can apply for leave

# Test overlapping leave
curl -s -X POST http://localhost:8000/api/leaves/apply \
  -H "Authorization: Bearer $EMP_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "leave_type": "casual",
    "start_date": "2026-06-16",
    "end_date": "2026-06-18",
    "reason": "Overlap test",
    "reporting_manager_id": "mgr-001"
  }' | python3 -m json.tool
# Expected: 400 Overlapping leave request exists

# Test past date
curl -s -X POST http://localhost:8000/api/leaves/apply \
  -H "Authorization: Bearer $EMP_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "leave_type": "casual",
    "start_date": "2025-01-01",
    "end_date": "2025-01-02",
    "reason": "Past date test",
    "reporting_manager_id": "mgr-001"
  }' | python3 -m json.tool
# Expected: 400 Start date cannot be in the past
```

---

## Step 5: View Notification Logs

```bash
# See notification service logs (all leave events are logged here)
docker-compose logs -f notification-service
```

You should see log entries like:
```
[NOTIFICATION] LEAVE APPLIED | Employee: emp-001 | Type: casual | ...
[NOTIFICATION] LEAVE APPROVED | Leave ID: xxx | Employee: emp-001 | ...
[NOTIFICATION] LEAVE REJECTED | Leave ID: xxx | Employee: emp-001 | ...
```

---

## Step 6: View Circuit Breaker Status

```bash
curl -s http://localhost:8000/health | python3 -m json.tool
```

Shows circuit breaker state for each upstream service (closed/open/half-open).

---

## Stopping and Cleanup

```bash
# Stop all services
docker-compose down

# Stop and remove all data (volumes)
docker-compose down -v

# Remove built images too
docker-compose down -v --rmi all
```

---

## Troubleshooting

### Services not starting?
```bash
# Check logs for a specific service
docker-compose logs auth-service
docker-compose logs leave-service

# Rebuild a specific service
docker-compose build auth-service
docker-compose up -d auth-service
```

### Database connection errors?
```bash
# Check if postgres is healthy
docker-compose ps postgres-auth postgres-leave

# Wait and retry - health checks may still be running
sleep 10
docker-compose up -d
```

### RabbitMQ connection refused?
RabbitMQ takes ~15-20 seconds to fully start. The services have retry logic built in. Check logs:
```bash
docker-compose logs rabbitmq
docker-compose logs notification-service
```

### Port conflicts?
If ports are in use, edit `docker-compose.yml` and change the host port mappings:
```yaml
ports:
  - "9000:8000"  # Change 8000 to 9000 on host
```

### Reset everything from scratch?
```bash
docker-compose down -v --rmi all
docker system prune -f
docker-compose up --build -d
```
