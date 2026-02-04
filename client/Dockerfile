FROM python:3.9-slim

WORKDIR /app

# Copy requirements from parent directory (build context must be project root)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy client code
COPY client/ .

# We don't expose a specific port in Dockerfile as it's dynamic or configured via env
# But typically we might want to expose a range if we were strict. 
# For internal docker network communication, EXPOSE is informational.

ENTRYPOINT ["python", "peer.py"]
