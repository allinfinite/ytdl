#!/bin/bash

# Create downloads directory if it doesn't exist
mkdir -p static/downloads

# Set the queue file
QUEUE_FILE="download_queue.txt"
PROCESSED_FILE="processed_downloads.txt"

# Create queue file if it doesn't exist
touch "$QUEUE_FILE"
touch "$PROCESSED_FILE"

# Function to add URL to queue
add_to_queue() {
    URL="$1"
    echo "$URL" >> "$QUEUE_FILE"
    echo "Added to queue: $URL"
}

# Function to display the current queue
show_queue() {
    if [ ! -s "$QUEUE_FILE" ]; then
        echo "Queue is empty."
    else
        echo "Current download queue:"
        cat -n "$QUEUE_FILE"
    fi
}

# Function to process the queue
process_queue() {
    # Navigate to downloads directory
    cd static/downloads
    
    # Check if queue is empty
    if [ ! -s "../$QUEUE_FILE" ]; then
        echo "Queue is empty. Nothing to download."
        cd ..
        return
    fi
    
    echo "Starting to process download queue..."
    
    # Process each URL in the queue
    while read -r URL; do
        # Skip empty lines
        [ -z "$URL" ] && continue
        
        # Skip commented lines
        [[ "$URL" =~ ^#.* ]] && continue
        
        echo "---------------------------------------------"
        echo "Downloading: $URL"
        echo "Started at: $(date)"
        
        # Check if it's a playlist
        if [[ "$URL" == *"playlist"* ]] || [[ "$URL" == *"list="* ]]; then
            echo "Detected playlist URL"
            # Download playlist with playlist options
            yt-dlp -i --yes-playlist -o "%(playlist)s/%(playlist_index)s - %(title)s.%(ext)s" "$URL"
        else
            # Download single video
            yt-dlp "$URL"
        fi
        
        # Check if download was successful
        if [ $? -eq 0 ]; then
            echo "Successfully downloaded: $URL"
            echo "$URL" >> "../$PROCESSED_FILE"
        else
            echo "Failed to download: $URL. Keeping in queue."
            echo "# FAILED: $URL" >> "../$QUEUE_FILE.new"
        fi
        
        echo "Completed at: $(date)"
        echo "---------------------------------------------"
    done < "../$QUEUE_FILE"
    
    # Clear the queue after processing
    cd ..
    > "$QUEUE_FILE"
    
    echo "Queue processing completed."
}

# Function to show help
show_help() {
    echo "Download Queue Manager"
    echo "----------------------"
    echo "Usage: ./download_queue.sh [OPTION] [URL]"
    echo ""
    echo "Options:"
    echo "  -a, --add URL      Add URL to download queue"
    echo "  -p, --process      Process the download queue"
    echo "  -s, --show         Show current download queue"
    echo "  -h, --help         Show this help message"
    echo ""
    echo "Examples:"
    echo "  ./download_queue.sh -a https://www.youtube.com/watch?v=VIDEO_ID"
    echo "  ./download_queue.sh -a https://www.youtube.com/playlist?list=PLAYLIST_ID"
    echo "  ./download_queue.sh -p"
    echo "  ./download_queue.sh -s"
}

# Main script logic
case "$1" in
    -a|--add)
        if [ -z "$2" ]; then
            echo "Error: No URL provided"
            show_help
            exit 1
        fi
        add_to_queue "$2"
        ;;
    -p|--process)
        process_queue
        ;;
    -s|--show)
        show_queue
        ;;
    -h|--help|*)
        show_help
        ;;
esac 