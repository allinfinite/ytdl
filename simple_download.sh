#!/bin/bash

# Create downloads directory if it doesn't exist
mkdir -p static/downloads

# Navigate to downloads directory
cd static/downloads

# Get URL from first argument
URL="$1"

if [ -z "$URL" ]; then
    echo "Please provide a URL as the first argument"
    echo "Usage: ./simple_download.sh <video_url>"
    exit 1
fi

echo "Downloading from URL: $URL"

# Run yt-dlp with minimal options
yt-dlp --no-playlist "$URL"

echo "Download completed. Files saved to $(pwd)" 