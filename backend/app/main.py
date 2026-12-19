import time

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from . import metrics
from .routes import auth, events, monitors, public

app = FastAPI(title="JobPulse", docs_url="/api/docs", openapi_url="/api/openapi.json")
for module in (auth, monitors, public, events):
    app.include_router(module.router)


@app.middleware("http")
async def measure(request: Request, call_next):
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # The route pattern, not the real path, which can contain secret tokens.
        route = getattr(request.scope.get("route"), "path", "unknown")
        metrics.requests.labels(request.method, route, status).inc()
        metrics.request_seconds.labels(route).observe(time.perf_counter() - started)


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    """Nginx only forwards /api, so this can only be reached from inside Docker."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
