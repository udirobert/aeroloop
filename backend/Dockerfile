FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY backend /app/backend
COPY frontend /app/frontend
COPY seed /app/seed

RUN chmod +x /app/backend/entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/app/backend/entrypoint.sh"]
