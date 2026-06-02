# Leave Management System - Microservices Architecture

## Overview
A backend microservices system for Employee Leave Management built with **Python (FastAPI)**, orchestrated with **Docker Compose**, using **PostgreSQL**, **RabbitMQ**, and **Consul**.

---

## Architecture Diagram

```
                           ┌──────────────────────┐
                           │     API Gateway       │
                           │   (FastAPI - :8000)   │
                           │  JWT Validation       │
                           │  Circuit Breaker      │
                           │  Distributed Tracing  │
                           └──────┬───────┬────────┘
                                  │       │
                    ┌─────────────┤       ├─────────────┐
                    │             │       │             │
            ┌───────▼──────┐ ┌───▼───────▼──┐ ┌───────▼──────────┐
            │ Auth Service │ │ Leave Service │ │ Notification Svc │
            │  (FastAPI)   │ │  (FastAPI)    │ │   (FastAPI)      │
            │   :8001      │ │   :8002       │ │    :8003         │
            └──────┬───────┘ └──────┬────────┘ └────────┬─────────┘
                   │                │                    │
            ┌──────▼───────┐ ┌──────▼────────┐          │
            │ PostgreSQL   │ │  PostgreSQL   │          │
            │ (auth_db)    │ │  (leave_db)   │          │
            │  :5433       │ │   :5434       │          │
            └──────────────┘ └───────────────┘          │
                   │                │                    │
                   └───────┬────────┘                    │
                           │                             │
                    ┌──────▼─────────────────────────────▼──┐
                    │           RabbitMQ (:5672/:15672)      │
                    │        (Message Broker - Topic Exch)   │
                    └───────────────────────────────────────┘
                           │
                    ┌──────▼──────────────┐
                    │   Consul (:8500)    │
                    │  Service Discovery  │
                    └─────────────────────┘
```

---

## Services

| Service               | Port  | Description                                        |
|-----------------------|-------|----------------------------------------------------|
| **API Gateway**       | 8000  | Single entry point, JWT validation, routing, circuit breaker |
| **Auth Service**      | 8001  | User management, JWT token generation, login/register |
| **Leave Service**     | 8002  | Leave balance, apply, approve/reject, history      |
| **Notification Svc**  | 8003  | Consumes RabbitMQ events, logs notifications       |
| **PostgreSQL (Auth)** | 5433  | User data persistence                              |
| **PostgreSQL (Leave)**| 5434  | Leave balance & request persistence                |
| **RabbitMQ**          | 5672/15672 | Async messaging (Management UI on 15672)       |
| **Consul**            | 8500  | Service discovery & health checks                  |

---

## Technology Stack

| Component              | Technology                          |
|------------------------|-------------------------------------|
| Language               | Python 3.11                         |
| Framework              | FastAPI                             |
| Database               | PostgreSQL 15                       |
| ORM                    | SQLAlchemy 2.0                      |
| Message Broker         | RabbitMQ 3 (Topic Exchange)         |
| Service Discovery      | Consul 1.15                         |
| API Gateway            | Custom FastAPI reverse proxy        |
| Authentication         | JWT (PyJWT) + bcrypt password hash  |
| Circuit Breaker        | pybreaker                           |
| Containerization       | Docker + Docker Compose             |
| Distributed Tracing    | X-Trace-Id header propagation       |

---

## Cross-Cutting Concerns

| Concern                   | Implementation                                                |
|---------------------------|---------------------------------------------------------------|
| **Authentication**        | JWT tokens with user_id, role, expiration                     |
| **Authorization**         | Role-based (employee/manager) enforced at gateway + services  |
| **Circuit Breaker**       | pybreaker per upstream service (fail_max=5, reset=10s)        |
| **Distributed Tracing**   | X-Trace-Id propagated through all requests                    |
| **Logging**               | Structured logging in all services                            |
| **Global Exception Handler** | Catch-all exception handlers returning 500 with logging   |
| **Notifications**         | RabbitMQ topic exchange with log-based notifications          |

---

## Pre-Defined Users (Seeded Automatically)

### Managers
| Email                   | Password      | ID       | Department   |
|-------------------------|---------------|----------|--------------|
| manager1@company.com    | Manager@123   | mgr-001  | Engineering  |
| manager2@company.com    | Manager@123   | mgr-002  | Product      |

### Employees
| Email                   | Password       | ID       | Reports To | Department   |
|-------------------------|----------------|----------|------------|--------------|
| employee1@company.com   | Employee@123   | emp-001  | mgr-001    | Engineering  |
| employee2@company.com   | Employee@123   | emp-002  | mgr-001    | Engineering  |
| employee3@company.com   | Employee@123   | emp-003  | mgr-002    | Product      |

---

## Default Leave Allocation (Auto-initialized)

| Leave Type       | Days Allocated |
|------------------|----------------|
| Casual Leave     | 12             |
| Sick Leave       | 10             |
| Privilege Leave  | 15             |

---

## API Endpoints

### Auth Service (`/api/auth`)

| Method | Endpoint                        | Auth Required | Description                    |
|--------|---------------------------------|---------------|--------------------------------|
| POST   | `/api/auth/register`            | No            | Register a new user            |
| POST   | `/api/auth/login`               | No            | Login and get JWT token        |
| GET    | `/api/auth/users/me`            | Yes           | Get current user profile       |
| GET    | `/api/auth/users/{user_id}`     | Yes           | Get user by ID (auth check)    |
| GET    | `/api/auth/users/{mgr_id}/team` | Yes (Manager) | Get team members               |

### Leave Service (`/api/leaves` & `/api/balance`)

| Method | Endpoint                             | Auth Required | Role     | Description                      |
|--------|--------------------------------------|---------------|----------|----------------------------------|
| GET    | `/api/balance`                       | Yes           | Any      | Get my leave balances            |
| GET    | `/api/balance/{employee_id}`         | Yes           | Manager  | Get employee's leave balance     |
| POST   | `/api/leaves/apply`                  | Yes           | Employee | Apply for leave                  |
| GET    | `/api/leaves/team`                   | Yes           | Manager  | View team leave requests         |
| PUT    | `/api/leaves/{id}/review`            | Yes           | Manager  | Approve or reject leave          |
| GET    | `/api/leaves/history`                | Yes           | Employee | View leave history (paginated)   |
| PUT    | `/api/leaves/{id}/cancel`            | Yes           | Employee | Cancel a leave request           |

---

## Environment Variables

| Variable               | Default Value                      | Service        |
|------------------------|------------------------------------|----------------|
| `DATABASE_URL`         | (see docker-compose.yml)           | auth, leave    |
| `JWT_SECRET`           | leave-mgmt-super-secret-key-2026   | all            |
| `JWT_ALGORITHM`        | HS256                              | all            |
| `JWT_EXPIRATION_MINUTES`| 60                                | auth           |
| `CONSUL_HOST`          | consul                             | all            |
| `CONSUL_PORT`          | 8500                               | all            |
| `RABBITMQ_HOST`        | rabbitmq                           | all            |
| `RABBITMQ_PORT`        | 5672                               | all            |
| `RABBITMQ_USER`        | guest                              | all            |
| `RABBITMQ_PASS`        | guest                              | all            |
| `AUTH_SERVICE_URL`     | http://auth-service:8001           | gateway, leave |

---

## Quick Start

```bash
# Clone or extract the project
cd leave-management-system

# Build and start all services
docker-compose up --build -d

# Check all services are running
docker-compose ps

# View logs
docker-compose logs -f
```

**Service URLs after startup:**
- API Gateway: http://localhost:8000
- Consul UI: http://localhost:8500
- RabbitMQ Management: http://localhost:15672 (guest/guest)

---

## Inter-Service Communication

### Synchronous (HTTP)
- **Client → API Gateway → Auth/Leave/Notification Services**: All API requests go through the gateway which validates JWT, injects user headers, and proxies to the correct upstream.

### Asynchronous (RabbitMQ)
- **Auth Service → RabbitMQ → Leave Service**: When a user is created, auth-service publishes a `user.created` event. Leave-service consumes it and initializes leave balances.
- **Leave Service → RabbitMQ → Notification Service**: When leaves are applied/approved/rejected/cancelled, leave-service publishes events. Notification-service consumes and logs them.

### Assumptions
1. All inter-service HTTP calls go through the API Gateway (not direct service-to-service).
2. RabbitMQ uses a **topic exchange** (`leave_events`) for flexible routing.
3. Notification service logs to stdout (no email/SMS).
4. Leave balances are auto-initialized when user_created events are received.
5. Each service has its own database (Database-per-service pattern).

---

## License
This project is for educational/assessment purposes.
