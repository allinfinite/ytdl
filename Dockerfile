FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies directly with latest yt-dlp
RUN pip install --upgrade pip && \
    pip install Flask Flask-CORS Werkzeug gunicorn && \
    pip install --upgrade yt-dlp

# Copy application files
COPY . .

# Create necessary directories and files
RUN mkdir -p static/downloads && \
    touch download_queue.txt processed_downloads.txt && \
    chmod +x *.sh

# Expose port
EXPOSE 5001

# Set environment variables
ENV PYTHONUNBUFFERED=1

# Run the application with Gunicorn
CMD ["gunicorn", "--bind", "0.0.0.0:5001", "--workers", "2", "--timeout", "120", "app:app"] 