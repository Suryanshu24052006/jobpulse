"""Serves the built React app. Only used by the one-container setup in deploy/.

With Docker Compose, Nginx does this instead.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

# The same protections nginx.conf adds.
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}


def serve_frontend(app: FastAPI, folder: str) -> None:
    root = Path(folder).resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (root / path).resolve()
        # React handles page addresses, so anything that isn't a file gets index.html.
        if not (file.is_relative_to(root) and file.is_file()):
            file = root / "index.html"
        return FileResponse(file, headers=HEADERS)
