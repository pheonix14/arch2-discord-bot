FROM python:3.13-slim

WORKDIR /app

# Install system dependencies for Pillow / fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt chess

COPY . .

CMD ["python", "main.py"]
