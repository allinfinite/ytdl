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
    """Download a single video directly using fallback strategies"""
    # Clean the URL
    url = url.strip()
    
    print(f"Direct download: {url}")
    
    # Get list of files before download
    files_before = set()
    if os.path.exists(DOWNLOAD_DIR):
        files_before = set(os.listdir(DOWNLOAD_DIR))
    
    # Use the fallback strategy for direct downloads too
    result = download_with_fallback(url, DOWNLOAD_DIR, audio_only, is_playlist=False)
    
    if result.returncode != 0:
        print("Error output:", result.stderr)
        raise Exception(f"Download failed: {result.stderr}")
    
    # Find the newly downloaded file by comparing before/after
    files_after = set(os.listdir(DOWNLOAD_DIR))
    new_files = files_after - files_before
    
    # Filter out temporary files
    new_files = [f for f in new_files if not f.startswith('.') and not f.endswith('.part') and not f.endswith('.ytdl')]
    
    if new_files:
        # Return the newest file if multiple were downloaded
        if len(new_files) == 1:
            return os.path.join(DOWNLOAD_DIR, new_files[0])
        else:
            # Get the most recently modified file
            newest = max(new_files, key=lambda f: os.path.getmtime(os.path.join(DOWNLOAD_DIR, f)))
            return os.path.join(DOWNLOAD_DIR, newest)
    
    # Fallback: find the most recently modified file
    all_files = [f for f in os.listdir(DOWNLOAD_DIR) 
                 if not f.startswith('.') and os.path.isfile(os.path.join(DOWNLOAD_DIR, f))
                 and not f.endswith('.part') and not f.endswith('.ytdl')]
    
    if all_files:
        newest = max(all_files, key=lambda f: os.path.getmtime(os.path.join(DOWNLOAD_DIR, f)))
        return os.path.join(DOWNLOAD_DIR, newest)
    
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

# Route to download file - use path converter to handle special characters
@app.route("/download/<path:filename>")
def download_file(filename):
    # Decode URL-encoded filename
    from urllib.parse import unquote
    filename = unquote(filename)
    path = os.path.join(DOWNLOAD_DIR, filename)
    
    if not os.path.exists(path):
        # Try to find a file that starts with this name (for truncated names)
        for file in os.listdir(DOWNLOAD_DIR):
            if file.startswith(filename.rstrip()) or filename.rstrip() in file:
                path = os.path.join(DOWNLOAD_DIR, file)
                break
    
    if not os.path.exists(path):
        return f"File not found: {filename}", 404
    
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

def get_platform_from_url(url):
    """Detect the platform from URL"""
    url_lower = url.lower()
    if 'instagram.com' in url_lower or 'instagr.am' in url_lower:
        return 'instagram'
    elif 'facebook.com' in url_lower or 'fb.watch' in url_lower or 'fb.com' in url_lower:
        return 'facebook'
    elif 'youtube.com' in url_lower or 'youtu.be' in url_lower:
        return 'youtube'
    elif 'tiktok.com' in url_lower:
        return 'tiktok'
    elif 'twitter.com' in url_lower or 'x.com' in url_lower:
        return 'twitter'
    return 'generic'

def download_with_fallback(url, download_dir, is_audio=False, is_playlist=False):
    """Download with multiple fallback strategies for problematic videos"""
    print(f"🚀 Starting fallback download for: {url}")
    print(f"   Options: audio={is_audio}, playlist={is_playlist}")
    
    platform = get_platform_from_url(url)
    print(f"   Detected platform: {platform}")
    
    # Platform-specific strategies
    instagram_strategies = [
        {
            "name": "Instagram with cookies and mobile UA",
            "base_cmd": ["yt-dlp", "--cookies", "cookies-ig.txt", 
                        "--user-agent", "Instagram 219.0.0.12.117 Android"],
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--extractor-retries", "5", "--fragment-retries", "5",
                "--add-header", "Accept-Language:en-US,en;q=0.9",
            ]
        },
        {
            "name": "Instagram mobile web",
            "base_cmd": ["yt-dlp", "--cookies", "cookies-ig.txt",
                        "--user-agent", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"],
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--extractor-retries", "5",
                "--add-header", "Accept:text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            ]
        },
        {
            "name": "Instagram desktop fallback",
            "base_cmd": ["yt-dlp", "--cookies", "cookies-ig.txt",
                        "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"],
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--extractor-retries", "5", "--sleep-interval", "2",
            ]
        },
    ]
    
    facebook_strategies = [
        {
            "name": "Facebook with cookies",
            "base_cmd": ["yt-dlp", "--cookies", "cookies.txt",
                        "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"],
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--extractor-retries", "5", "--fragment-retries", "5",
                "--add-header", "Accept-Language:en-US,en;q=0.9",
            ]
        },
        {
            "name": "Facebook mobile",
            "base_cmd": ["yt-dlp", "--cookies", "cookies.txt",
                        "--user-agent", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"],
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--extractor-retries", "5",
            ]
        },
        {
            "name": "Facebook without cookies",
            "base_cmd": ["yt-dlp",
                        "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"],
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--extractor-retries", "5", "--sleep-interval", "2",
            ]
        },
    ]
    
    # Generic/YouTube strategies
    generic_strategies = [
        {
            "name": "Standard with enhanced anti-detection",
            "base_cmd": ["yt-dlp", "--cookies", "cookies.txt", "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"],
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--sleep-interval", "1", "--max-sleep-interval", "5",
                "--extractor-retries", "3", "--fragment-retries", "3"
            ]
        },
        {
            "name": "Alternative User-Agent + Proxy-like headers",
            "base_cmd": ["yt-dlp", "--cookies", "cookies.txt", "--user-agent", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"],
            "options": [
                "--add-header", "Accept-Language:en-US,en;q=0.9",
                "--add-header", "Accept-Encoding:gzip, deflate, br",
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--sleep-interval", "2", "--max-sleep-interval", "8",
                "--extractor-retries", "5"
            ]
        },
        {
            "name": "iOS User-Agent simulation",
            "base_cmd": ["yt-dlp", "--cookies", "cookies.txt", "--user-agent", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"],
            "options": [
                "--add-header", "Accept:text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--sleep-interval", "3", "--max-sleep-interval", "10",
                "--extractor-retries", "5"
            ]
        },
        {
            "name": "Embedded player extraction",
            "base_cmd": ["yt-dlp", "--cookies", "cookies.txt", "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"],
            "options": [
                "--extractor-args", "youtube:player_client=web,tv",
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--sleep-interval", "4", "--max-sleep-interval", "12",
                "--extractor-retries", "3"
            ]
        },
        {
            "name": "Anonymous with reduced quality",
            "base_cmd": ["yt-dlp", "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"],
            "options": [
                "--no-write-info-json", "--no-write-description", "--no-write-thumbnail",
                "--sleep-interval", "5", "--max-sleep-interval", "15",
                "--extractor-retries", "8",
                "--socket-timeout", "30"
            ]
        }
    ]
    
    # Select strategies based on platform - try platform-specific first, then generic
    if platform == 'instagram':
        strategies = instagram_strategies + generic_strategies
    elif platform == 'facebook':
        strategies = facebook_strategies + generic_strategies
    else:
        strategies = generic_strategies
    
    for i, strategy in enumerate(strategies):
        print(f"Trying strategy {i+1}: {strategy['name']}")
        
        # Use the strategy's specific base command
        cmd = strategy["base_cmd"].copy()
        cmd.extend(strategy["options"])
        
        # Add format and output options with more conservative settings for later strategies
        if is_audio:
            cmd.extend([
                "--extract-audio", "--audio-format", "mp3", "--audio-quality", "0",
                "--format", "bestaudio/worst"
            ])
        else:
            # Use progressively more conservative quality settings
            if i == 0:
                cmd.extend(["--format", "best[height<=720]/best[height<=480]/best"])
            elif i <= 2:
                cmd.extend(["--format", "best[height<=480]/best[height<=360]/worst"])
            else:
                cmd.extend(["--format", "worst/best"])
        
        # Add playlist/output options with sanitized filenames
        # Use --restrict-filenames for cleaner filenames on some platforms
        if platform in ['instagram', 'facebook', 'tiktok', 'twitter']:
            # For social media, use a cleaner output template that handles missing titles
            if is_playlist:
                cmd.extend(["-i", "--yes-playlist", 
                           "-o", f"{download_dir}/%(playlist)s/%(playlist_index)s - %(title,.100)s.%(ext)s",
                           "--windows-filenames"])  # Removes characters that are problematic
            else:
                cmd.extend(["--no-playlist", 
                           "-o", f"{download_dir}/%(title,.100)s [%(id)s].%(ext)s",
                           "--windows-filenames"])
        else:
            if is_playlist:
                cmd.extend(["-i", "--yes-playlist", "-o", f"{download_dir}/%(playlist)s/%(playlist_index)s - %(title)s.%(ext)s"])
            else:
                cmd.extend(["--no-playlist", "-o", f"{download_dir}/%(title)s.%(ext)s"])
        
        cmd.append(url)
        
        print(f"Command: {' '.join(cmd[:8])}...{cmd[-1]}")  # Shortened output for readability
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print(f"✅ Success with strategy: {strategy['name']}")
            return result
        else:
            print(f"❌ Strategy {i+1} failed: {result.stderr[:200]}...")  # Truncate long errors
            if i < len(strategies) - 1:
                print("Trying next strategy...")
                time.sleep(3 + i)  # Longer waits between attempts
    
    print("❌ All download strategies failed")
    return result  # Return the last failed result

def transcribe_video_file(video_path):
    """Transcribe video using SFSpeechRecognizer (macOS only)"""
    import platform

    # Check if running on macOS
    if platform.system() != 'Darwin':
        raise Exception("Transcription with SFSpeechRecognizer requires macOS")

    # Get the Swift script path (use chunked version for better performance)
    script_path = os.path.join(os.path.dirname(__file__), 'transcribe_video_chunked.swift')

    if not os.path.exists(script_path):
        raise Exception("Transcription script not found")

    # Generate output path for SRT file
    video_url = os.path.splitext(video_path)[0]
    srt_path = f"{video_url}.srt"

    # Create a temporary audio file path
    temp_audio_path = f"{video_url}_temp_audio.m4a"
    audio_extracted = False

    print(f"Transcribing: {video_path}")

    try:
        # Step 1: Extract audio from video using ffmpeg
        print("Step 1: Extracting audio from video...")
        extract_result = subprocess.run(
            ['ffmpeg', '-i', video_path, '-vn', '-acodec', 'copy', '-y', temp_audio_path],
            capture_output=True,
            text=True,
            timeout=120  # 2 minute timeout for extraction
        )

        if extract_result.returncode != 0:
            # If copy fails, try re-encoding
            print("Direct audio copy failed, trying with re-encoding...")
            extract_result = subprocess.run(
                ['ffmpeg', '-i', video_path, '-vn', '-acodec', 'aac', '-b:a', '128k', '-y', temp_audio_path],
                capture_output=True,
                text=True,
                timeout=120
            )

            if extract_result.returncode != 0:
                raise Exception(f"Failed to extract audio: {extract_result.stderr}")

        if not os.path.exists(temp_audio_path):
            raise Exception("Audio extraction completed but file not found")

        audio_extracted = True
        print(f"✓ Audio extracted to: {temp_audio_path}")

        # Step 2: Transcribe the audio file
        print("Step 2: Transcribing audio...")
        print(f"Output will be: {srt_path}")

        result = subprocess.run(
            ['swift', script_path, temp_audio_path, srt_path],
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout for transcription
        )

        print("Swift script output:", result.stdout)

        if result.returncode != 0:
            print("Swift script errors:", result.stderr)
            raise Exception(f"Transcription failed: {result.stderr}")

        # Check if SRT file was created
        if os.path.exists(srt_path):
            print(f"✓ Transcription completed: {srt_path}")
            return srt_path
        else:
            raise Exception("SRT file was not created")

    except subprocess.TimeoutExpired:
        raise Exception("Transcription timed out")
    except Exception as e:
        raise Exception(f"Transcription error: {str(e)}")
    finally:
        # Clean up temporary audio file
        if audio_extracted and os.path.exists(temp_audio_path):
            try:
                os.remove(temp_audio_path)
                print(f"✓ Cleaned up temporary audio file")
            except Exception as e:
                print(f"Warning: Could not delete temporary audio file: {e}")

@app.route("/extract_audio/<path:filename>", methods=["POST"])
def extract_audio(filename):
    """Extract audio from a video file"""
    try:
        from urllib.parse import unquote
        filename = unquote(filename)

        video_path = os.path.join(DOWNLOAD_DIR, filename)

        if not os.path.exists(video_path):
            return jsonify({"success": False, "message": "Video file not found"}), 404

        # Check if it's a video file
        video_extensions = ['.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv', '.webm']
        if not any(filename.lower().endswith(ext) for ext in video_extensions):
            return jsonify({"success": False, "message": "File is not a video file"}), 400

        # Generate output audio filename
        base_name = os.path.splitext(filename)[0]
        audio_filename = f"{base_name}.mp3"
        audio_path = os.path.join(DOWNLOAD_DIR, audio_filename)

        # Check if audio file already exists
        if os.path.exists(audio_path):
            return jsonify({
                "success": True,
                "message": "Audio file already exists",
                "audio_file": audio_filename,
                "download_url": f"/download/{audio_filename}"
            })

        print(f"Extracting audio from: {video_path}")

        # Extract audio using ffmpeg
        result = subprocess.run(
            ['ffmpeg', '-i', video_path, '-vn', '-acodec', 'libmp3lame', '-q:a', '2', '-y', audio_path],
            capture_output=True,
            text=True,
            timeout=120
        )

        if result.returncode != 0:
            print(f"Error extracting audio: {result.stderr}")
            return jsonify({"success": False, "message": f"Failed to extract audio: {result.stderr[:200]}"}), 500

        if not os.path.exists(audio_path):
            return jsonify({"success": False, "message": "Audio extraction completed but file not found"}), 500

        print(f"✓ Audio extracted to: {audio_path}")

        return jsonify({
            "success": True,
            "message": "Audio extracted successfully",
            "audio_file": audio_filename,
            "download_url": f"/download/{audio_filename}"
        })

    except subprocess.TimeoutExpired:
        return jsonify({"success": False, "message": "Audio extraction timed out"}), 500
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route("/check_audio/<path:filename>")
def check_audio(filename):
    """Check if an audio file exists for a video"""
    try:
        from urllib.parse import unquote
        filename = unquote(filename)

        # Get the potential audio filename
        base_name = os.path.splitext(filename)[0]
        audio_filename = f"{base_name}.mp3"
        audio_path = os.path.join(DOWNLOAD_DIR, audio_filename)

        if os.path.exists(audio_path):
            return jsonify({
                "exists": True,
                "audio_file": audio_filename,
                "download_url": f"/download/{audio_filename}"
            })
        else:
            return jsonify({"exists": False})

    except Exception as e:
        return jsonify({"exists": False, "error": str(e)}), 500

@app.route("/health")
def health_check():
    """Health check endpoint for Coolify and load balancers"""
    return jsonify({"status": "healthy", "service": "ytdl", "port": 5001}), 200

# Run Flask app
if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5001)
