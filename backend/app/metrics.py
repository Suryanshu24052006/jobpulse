from prometheus_client import Counter, Gauge, Histogram

requests = Counter("jobpulse_requests_total", "API requests", ["method", "route", "status"])
request_seconds = Histogram("jobpulse_request_seconds", "API response time", ["route"])
checks = Counter("jobpulse_checks_total", "Website checks", ["result"])
alerts = Counter("jobpulse_alerts_total", "Alerts", ["result"])
queue_length = Gauge("jobpulse_queue_length", "Jobs waiting for a worker")
