FROM python:3.12-slim

# Keep Python output unbuffered so container logs appear immediately.
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first so Docker can cache this layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only the application code; tests and local files are not needed at runtime.
COPY app ./app

# Run as a non-root user. The service does not need to write to the image.
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

# The API port is configurable through the environment. The default keeps
# `docker run` usable without any extra settings.
ENV API_PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${API_PORT}"]
