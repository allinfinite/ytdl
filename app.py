from flask import Flask, render_template, request, send_file, redirect, url_for, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_cors import CORS
import subprocess
import os
import threading
import time
import json

# Create Flask app
app = Flask(__name__)

# Apply ProxyFix middleware after app initialization
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

# Enable CORS to handle cross-origin requests
CORS(app)

# Directory to save downloaded videos
DOWNLOAD_DIR = "static/downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Download queue management
QUEUE_FILE = "download_queue.txt"
PROCESSED_FILE = "processed_downloads.txt"

# Create queue files if they don't exist
for file in [QUEUE_FILE, PROCESSED_FILE]:
    if not os.path.exists(file):
        open(file, 'a').close()

# Global variables to track queue processing
queue_processing = False
current_download = None
download_progress = {}

def add_to_queue(url):
    """Add a URL to the download queue"""
    with open(QUEUE_FILE, 'a') as queue_file:
        queue_file.write(f"{url}\n")
    return True

def get_queue():
    """Get the current download queue"""
    if os.path.exists(QUEUE_FILE):
        with open(QUEUE_FILE, 'r') as queue_file:
            urls = [line.strip() for line in queue_file if line.strip() and not line.startswith('#')]
        return urls
    return []

def process_queue_background():
    """Process the download queue in the background"""
    global queue_processing, current_download, download_progress
    
    queue_processing = True
    try:
        while True:
            urls = get_queue()
            if not urls:  # No more URLs to process
                break
                
            url = urls[0]  # Process first URL in queue
            
            # Skip invalid URLs (like search results)
            if "youtube.com/results" in url or not url.startswith("http"):
                print(f"Skipping invalid URL: {url}")
                remove_first_url_from_queue()
                continue
            
            # Check if it's a URL with options (format: "url|audio" or just "url")
            url_parts = url.split('|')
            actual_url = url_parts[0]
            is_audio = len(url_parts) > 1 and url_parts[1] == 'audio'
            
            current_download = actual_url
            download_progress[actual_url] = {"status": "downloading", "progress": 0}
            
            # Determine if it's a playlist
            is_playlist = "playlist" in actual_url or "list=" in actual_url
            
            # Build command based on URL type and format
            cmd = ["yt-dlp", "--cookies", "cookies.txt", "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"]
            
            # Add enhanced anti-detection options
            cmd.extend([
                "--no-write-info-json",
                "--no-write-description", 
                "--no-write-thumbnail",
                "--no-write-annotations",
                "--sleep-interval", "1",
                "--max-sleep-interval", "5",
                "--extractor-retries", "3",
                "--fragment-retries", "3",
                "--skip-unavailable-fragments",
                "--abort-on-unavailable-fragment"
            ])
            
            if is_audio:
                # Audio-only options
                cmd.extend([
                    "--extract-audio",
                    "--audio-format", "mp3",
                    "--audio-quality", "0",  # Best quality
                    "--format", "bestaudio"  # Ensure we get audio, not storyboard
                ])
                
                if is_playlist:
                    cmd.extend([
                        "-i",
                        "--yes-playlist",
                        "-o", f"{DOWNLOAD_DIR}/%(playlist)s/%(playlist_index)s - %(title)s.%(ext)s",
                    ])
                else:
                    cmd.extend([
                        "--no-playlist",
                        "-o", f"{DOWNLOAD_DIR}/%(title)s.%(ext)s",
                    ])
            else:
                # Normal video options - specify format to avoid storyboards
                cmd.extend([
                    "--format", "best[height<=1080]/best[height<=720]/best"  # Prefer good quality video
                ])
                
                if is_playlist:
                    cmd.extend([
                        "-i",
                        "--yes-playlist",
                        "-o", f"{DOWNLOAD_DIR}/%(playlist)s/%(playlist_index)s - %(title)s.%(ext)s",
                    ])
                else:
                    cmd.extend([
                        "--no-playlist",
                        "-o", f"{DOWNLOAD_DIR}/%(title)s.%(ext)s",
                    ])
            
            # Add the URL
            cmd.append(actual_url)
            
            # Try fallback download strategies for problematic videos
            print(f"Processing: {actual_url}")
            
            # Use fallback strategy instead of single attempt
            process = download_with_fallback(actual_url, DOWNLOAD_DIR, is_audio, is_playlist)
            
            # Update progress and remove from queue
            if process.returncode == 0:
                download_progress[actual_url] = {"status": "completed", "progress": 100}
                # Add to processed file
                with open(PROCESSED_FILE, 'a') as processed_file:
                    processed_file.write(f"{url}\n")
                print(f"✅ Completed: {actual_url}")
            else:
                download_progress[actual_url] = {"status": "failed", "progress": 0, "error": process.stderr}
                # Keep failed downloads with a comment
                with open(f"{QUEUE_FILE}.failed", 'a') as failed_file:
                    failed_file.write(f"# FAILED: {url}\n")
                print(f"❌ Failed: {actual_url} - {process.stderr}")
            
            # Remove this URL from the queue (whether successful or failed)
            remove_first_url_from_queue()
            
            time.sleep(1)  # Small delay between downloads
    
    except Exception as e:
        print(f"Error processing queue: {e}")
    
    finally:
        queue_processing = False
        current_download = None

def remove_first_url_from_queue():
    """Remove the first URL from the queue file"""
    try:
        urls = get_queue()
        if urls:
            # Write all URLs except the first one back to the file
            with open(QUEUE_FILE, 'w') as queue_file:
                for url in urls[1:]:
                    queue_file.write(f"{url}\n")
    except Exception as e:
        print(f"Error removing URL from queue: {e}")

# Function to download a video directly (for backward compatibility)
def download_video(url, audio_only=False):
    """Download a single video directly"""
    # Clean the URL
    url = url.strip()
    
    # Get base filename from URL for tracking
    import hashlib
    url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
    base_output = f"download_{url_hash}"
    
    # Build command with options based on whether audio_only is specified
    cmd = ["yt-dlp", "--cookies", "cookies.txt", "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"]
    
    # Add enhanced anti-detection options
    cmd.extend([
        "--no-write-info-json",
        "--no-write-description",
        "--no-write-thumbnail",
        "--no-write-annotations",
        "--sleep-interval", "1",
        "--max-sleep-interval", "5",
        "--extractor-retries", "3",
        "--fragment-retries", "3",
        "--skip-unavailable-fragments",
        "--abort-on-unavailable-fragment"
    ])
    
    if audio_only:
        # Audio-only options
        cmd.extend([
            "--extract-audio",
            "--audio-format", "mp3",
            "--audio-quality", "0",  # Best quality
            "--format", "bestaudio",  # Ensure we get audio, not storyboard
            "--no-playlist",
            "-o", os.path.join(DOWNLOAD_DIR, f"{base_output}.%(ext)s"),
        ])
    else:
        # Normal video options - specify format to avoid storyboards
        cmd.extend([
            "--format", "best[height<=1080]/best[height<=720]/best",  # Prefer good quality video
            "--no-playlist",
            "-o", os.path.join(DOWNLOAD_DIR, f"{base_output}.%(ext)s"),
        ])
    
    # Add the URL
    cmd.append(url)
    
    print(f"Running command: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print("Error output:", result.stderr)
        raise Exception(f"Download failed: {result.stderr}")
    
    # Find the downloaded file
    for file in os.listdir(DOWNLOAD_DIR):
        if file.startswith(base_output):
            return os.path.join(DOWNLOAD_DIR, file)
    
    raise Exception("Download completed but couldn't find the file")

def search_youtube(query):
    """Search YouTube and return the first video URL"""
    try:
        # Use yt-dlp to search YouTube and get the first result
        cmd = [
            "yt-dlp",
            "--cookies", "cookies.txt",
            "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "--dump-json",
            "--no-download",
            "--playlist-end", "1",  # Only get the first result
            f"ytsearch1:{query}"  # Search for 1 result
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            raise Exception(f"Search failed: {result.stderr}")
        
        # Parse the JSON output
        video_info = json.loads(result.stdout.strip())
        
        return {
            "url": video_info.get("webpage_url"),
            "title": video_info.get("title"),
            "duration": video_info.get("duration"),
            "uploader": video_info.get("uploader"),
            "view_count": video_info.get("view_count"),
            "thumbnail": video_info.get("thumbnail")
        }
    
    except Exception as e:
        print(f"Error searching YouTube: {e}")
        return None

# Home page with form
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        url = request.form.get("url")
        download_option = request.form.get("download_option", "direct")
        
        if url:
            if download_option == "queue":
                # Add to queue
                add_to_queue(url)
                queue_urls = get_queue()
                return render_template("Index.html", 
                                      queue_message=f"Added to queue: {url}",
                                      queue_urls=queue_urls,
                                      queue_count=len(queue_urls))
            elif download_option == "audio":
                # Download audio only
                try:
                    filename = download_video(url, audio_only=True)
                    is_audio = filename.endswith('.mp3') or filename.endswith('.m4a') or filename.endswith('.opus')
                    
                    return render_template("Index.html", 
                                        filename=os.path.basename(filename),
                                        is_audio=is_audio,
                                        download_path=f"/download/{os.path.basename(filename)}")
                except Exception as e:
                    return render_template("Index.html", error=str(e))
            elif download_option == "audio_queue":
                # Add to queue as audio-only
                add_to_queue(f"{url}|audio")
                queue_urls = get_queue()
                return render_template("Index.html", 
                                      queue_message=f"Added to queue (audio only): {url}",
                                      queue_urls=queue_urls,
                                      queue_count=len(queue_urls))
            else:
                # Direct download (original behavior)
                try:
                    filename = download_video(url)
                    # Check what kind of file we have
                    is_image = any(filename.endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.webp'])
                    is_storyboard = filename.endswith('.mhtml')
                    
                    return render_template("Index.html", 
                                        filename=os.path.basename(filename),
                                        is_image=is_image,
                                        is_storyboard=is_storyboard,
                                        download_path=f"/download/{os.path.basename(filename)}")
                except Exception as e:
                    return render_template("Index.html", error=str(e))
    
    # Get the current queue for display
    queue_urls = get_queue()
    
    return render_template("Index.html", 
                          queue_urls=queue_urls,
                          queue_count=len(queue_urls),
                          queue_processing=queue_processing,
                          current_download=current_download)

# Route to download file
@app.route("/download/<filename>")
def download_file(filename):
    path = os.path.join(DOWNLOAD_DIR, filename)
    return send_file(path, as_attachment=True)

# Queue management routes
@app.route("/queue/add", methods=["POST"])
def queue_add():
    url = request.form.get("url")
    if url:
        success = add_to_queue(url)
        return jsonify({"success": success, "message": f"Added to queue: {url}"})
    return jsonify({"success": False, "message": "No URL provided"}), 400

@app.route("/queue/process", methods=["POST"])
def queue_process():
    global queue_processing
    
    if queue_processing:
        return jsonify({"success": False, "message": "Queue is already being processed"}), 400
    
    # Start processing in a background thread
    threading.Thread(target=process_queue_background).start()
    
    return jsonify({"success": True, "message": "Queue processing started"})

@app.route("/queue/status")
def queue_status():
    return jsonify({
        "processing": queue_processing,
        "current_download": current_download,
        "queue_count": len(get_queue()),
        "progress": download_progress
    })

@app.route("/queue/clear", methods=["POST"])
def queue_clear():
    open(QUEUE_FILE, 'w').close()
    return jsonify({"success": True, "message": "Queue cleared"})

@app.route("/search", methods=["POST"])
def search():
    """Search YouTube and return the first video result"""
    # Debug logging
    print(f"Request method: {request.method}")
    print(f"Request form data: {request.form}")
    print(f"Request args: {request.args}")
    print(f"Content type: {request.content_type}")
    
    query = request.form.get("query") or request.json.get("query") if request.is_json else None
    
    print(f"Extracted query: '{query}'")
    
    if not query:
        return jsonify({"success": False, "message": "No search query provided"}), 400
    
    result = search_youtube(query)
    
    if result:
        return jsonify({"success": True, "result": result})
    else:
        return jsonify({"success": False, "message": "No results found or search failed"}), 404

@app.route("/downloads")
def list_downloads():
    """List all downloaded files"""
    try:
        files = []
        if os.path.exists(DOWNLOAD_DIR):
            for filename in os.listdir(DOWNLOAD_DIR):
                if filename.startswith('.'):  # Skip hidden files
                    continue
                    
                file_path = os.path.join(DOWNLOAD_DIR, filename)
                if os.path.isfile(file_path):
                    # Get file info
                    stat = os.stat(file_path)
                    file_info = {
                        'name': filename,
                        'size': stat.st_size,
                        'size_formatted': format_file_size(stat.st_size),
                        'modified': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(stat.st_mtime)),
                        'type': get_file_type(filename)
                    }
                    files.append(file_info)
        
        # Sort files by modification time (newest first)
        files.sort(key=lambda x: x['name'], reverse=True)
        
        return jsonify({'files': files})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route("/downloads/delete/<filename>", methods=["POST"])
def delete_download(filename):
    """Delete a specific downloaded file"""
    try:
        file_path = os.path.join(DOWNLOAD_DIR, filename)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            os.remove(file_path)
            return jsonify({'success': True, 'message': f'File {filename} deleted successfully'})
        else:
            return jsonify({'success': False, 'message': 'File not found'}), 404
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route("/downloads/clear", methods=["POST"])
def clear_downloads():
    """Delete all downloaded files"""
    try:
        deleted_count = 0
        if os.path.exists(DOWNLOAD_DIR):
            for filename in os.listdir(DOWNLOAD_DIR):
                if filename.startswith('.'):  # Skip hidden files
                    continue
                file_path = os.path.join(DOWNLOAD_DIR, filename)
                if os.path.isfile(file_path):
                    os.remove(file_path)
                    deleted_count += 1
        return jsonify({'success': True, 'message': f'Deleted {deleted_count} files'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

def format_file_size(size_bytes):
    """Format file size in human readable format"""
    if size_bytes == 0:
        return "0 B"
    size_names = ["B", "KB", "MB", "GB"]
    import math
    i = int(math.floor(math.log(size_bytes, 1024)))
    p = math.pow(1024, i)
    s = round(size_bytes / p, 2)
    return f"{s} {size_names[i]}"

def get_file_type(filename):
    """Get file type based on extension"""
    ext = filename.lower().split('.')[-1] if '.' in filename else ''
    if ext in ['mp4', 'avi', 'mkv', 'mov', 'wmv', 'flv', 'webm']:
        return 'video'
    elif ext in ['mp3', 'm4a', 'wav', 'flac', 'aac', 'ogg']:
        return 'audio'
    elif ext in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
        return 'image'
    else:
        return 'other'

def download_with_fallback(url, download_dir, is_audio=False, is_playlist=False):
    """Download with multiple fallback strategies for problematic videos"""
    base_cmd = ["yt-dlp", "--cookies", "cookies.txt", "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"]
    
    # Strategy 1: Standard download with anti-detection
    strategies = [
        {
            "name": "Standard with anti-detection",
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--sleep-interval", "1", "--max-sleep-interval", "5",
                "--extractor-retries", "3", "--fragment-retries", "3"
            ]
        },
        {
            "name": "Cookies from browser fallback",
            "options": [
                "--cookies-from-browser", "chrome",
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--sleep-interval", "2", "--max-sleep-interval", "8"
            ]
        },
        {
            "name": "No cookies (anonymous)",
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--sleep-interval", "3", "--max-sleep-interval", "10",
                "--extractor-retries", "5"
            ]
        }
    ]
    
    for i, strategy in enumerate(strategies):
        print(f"Trying strategy {i+1}: {strategy['name']}")
        
        cmd = base_cmd.copy()
        if i > 1:  # No cookies strategy
            cmd = ["yt-dlp", "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"]
        elif i == 1:  # Browser cookies strategy
            cmd = ["yt-dlp", "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"]
        
        cmd.extend(strategy["options"])
        
        # Add format and output options
        if is_audio:
            cmd.extend([
                "--extract-audio", "--audio-format", "mp3", "--audio-quality", "0",
                "--format", "bestaudio"
            ])
        else:
            cmd.extend(["--format", "best[height<=720]/best[height<=480]/best"])
        
        # Add playlist/output options
        if is_playlist:
            cmd.extend(["-i", "--yes-playlist", "-o", f"{download_dir}/%(playlist)s/%(playlist_index)s - %(title)s.%(ext)s"])
        else:
            cmd.extend(["--no-playlist", "-o", f"{download_dir}/%(title)s.%(ext)s"])
        
        cmd.append(url)
        
        print(f"Command: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print(f"✅ Success with strategy: {strategy['name']}")
            return result
        else:
            print(f"❌ Strategy {i+1} failed: {result.stderr}")
            if i < len(strategies) - 1:
                print("Trying next strategy...")
                time.sleep(2)  # Wait before next attempt
    
    print("❌ All download strategies failed")
    return result  # Return the last failed result

@app.route("/health")
def health_check():
    """Health check endpoint for Coolify and load balancers"""
    return jsonify({"status": "healthy", "service": "ytdl", "port": 5001}), 200

# Run Flask app
if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5001)
