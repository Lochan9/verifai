FROM python:3.11-slim

WORKDIR /app

# Install ALL system dependencies including libmagic
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    postgresql-client \
    libmagic1 \
    libmagic-dev \
    file \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create credentials directory
RUN mkdir -p /app/credentials

# Copy Google credentials
COPY google-credentials.json /app/credentials/google-credentials.json

# Expose port
EXPOSE 8080

# Start app
CMD exec uvicorn main:app --host 0.0.0.0 --port 8080