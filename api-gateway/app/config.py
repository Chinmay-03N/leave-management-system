import os

CONSUL_HOST = os.getenv("CONSUL_HOST", "localhost")
CONSUL_PORT = int(os.getenv("CONSUL_PORT", 8500))

AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8001")
LEAVE_SERVICE_URL = os.getenv("LEAVE_SERVICE_URL", "http://localhost:8002")
NOTIFICATION_SERVICE_URL = os.getenv("NOTIFICATION_SERVICE_URL", "http://localhost:8003")

JWT_SECRET = os.getenv("JWT_SECRET", "leave-mgmt-super-secret-key-2026")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

# Circuit breaker settings
CB_FAIL_MAX = 5
CB_RESET_TIMEOUT = 10
