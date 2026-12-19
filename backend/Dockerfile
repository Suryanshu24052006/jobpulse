FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv

# Dependencies go in first, so editing code doesn't reinstall them.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations migrations
COPY app app

# Don't run as root.
RUN useradd --create-home jobpulse
USER jobpulse

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--no-access-log"]
