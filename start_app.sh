#!/bin/bash

# Kill any process running on port 5001
PORT=5001
echo "Checking for processes using port $PORT..."

# Check if port is in use
if lsof -i :$PORT > /dev/null; then
    echo "Port $PORT is in use. Killing process..."
    # Find PID of process using port and kill it
    PID=$(lsof -ti :$PORT)
    if [ ! -z "$PID" ]; then
        echo "Killing process $PID..."
        kill -9 $PID
        echo "Process killed."
        # Wait a moment to ensure port is released
        sleep 1
    fi
else
    echo "Port $PORT is not in use."
fi

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    echo "Activating virtual environment..."
    source venv/bin/activate
fi

# Start the Flask app
echo "Starting Flask application..."
python3 app.py

# Deactivate virtual environment on exit
if [ -d "venv" ]; then
    deactivate 2>/dev/null || true
fi 