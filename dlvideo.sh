#!/bin/bash

# Display progress message
echo "Creating virtual environment..."

# Create virtual environment
python3 -m venv venv

# Display progress message
echo "Activating virtual environment..."

# Activate virtual environment
source venv/bin/activate

# Display progress message
echo "Installing dependencies..."

# Install dependencies
pip install Flask yt-dlp Flask-CORS

# Display progress message
echo "Running the Flask app..."

# Run the Flask app in the foreground
python3 app.py &

# Give Flask some time to start
sleep 3

# Display progress message
echo "Opening web browser..."

# Open the default web browser to the app's URL
if which xdg-open > /dev/null
then
  xdg-open http://127.0.0.1:5001
elif which open > /dev/null
then
  open http://127.0.0.1:5001
else
  echo "Please open a browser and navigate to http://127.0.0.1:5001"
fi

# Keep the terminal session open to maintain the virtual environment
echo "Press [CTRL+C] to stop the Flask app and deactivate the virtual environment."
wait
