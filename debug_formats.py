#!/usr/bin/env python3
"""
Debug script to check available formats for a YouTube URL
This helps troubleshoot why some videos download as storyboards instead of actual videos.
"""

import subprocess
import sys
import json

def check_formats(url):
    """Check what formats are available for a given URL"""
    print(f"🔍 Checking formats for: {url}")
    print("=" * 60)
    
    # Command to list all available formats
    cmd = [
        "yt-dlp",
        "--cookies", "cookies.txt",
        "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "--list-formats",
        url
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Available formats:")
            print(result.stdout)
        else:
            print("❌ Error checking formats:")
            print(result.stderr)
            
        print("\n" + "=" * 60)
        
        # Also get JSON info
        cmd_json = [
            "yt-dlp",
            "--cookies", "cookies.txt",
            "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "--dump-json",
            "--no-download",
            url
        ]
        
        result_json = subprocess.run(cmd_json, capture_output=True, text=True)
        
        if result_json.returncode == 0:
            try:
                video_info = json.loads(result_json.stdout.strip())
                print("📋 Video Information:")
                print(f"  Title: {video_info.get('title', 'Unknown')}")
                print(f"  Duration: {video_info.get('duration', 'Unknown')} seconds")
                print(f"  Uploader: {video_info.get('uploader', 'Unknown')}")
                print(f"  Available formats count: {len(video_info.get('formats', []))}")
                
                # Check if there are actual video formats
                video_formats = [f for f in video_info.get('formats', []) 
                               if f.get('vcodec') and f.get('vcodec') != 'none']
                audio_formats = [f for f in video_info.get('formats', []) 
                               if f.get('acodec') and f.get('acodec') != 'none']
                
                print(f"  Video formats: {len(video_formats)}")
                print(f"  Audio formats: {len(audio_formats)}")
                
                if video_formats:
                    print("\n🎬 Sample video formats:")
                    for i, fmt in enumerate(video_formats[:5]):  # Show first 5
                        print(f"    {fmt.get('format_id', 'N/A')}: {fmt.get('resolution', 'N/A')} "
                              f"({fmt.get('ext', 'N/A')}) - {fmt.get('vcodec', 'N/A')}")
                
                if audio_formats:
                    print("\n🎵 Sample audio formats:")
                    for i, fmt in enumerate(audio_formats[:5]):  # Show first 5
                        print(f"    {fmt.get('format_id', 'N/A')}: {fmt.get('abr', 'N/A')}kbps "
                              f"({fmt.get('ext', 'N/A')}) - {fmt.get('acodec', 'N/A')}")
                        
            except json.JSONDecodeError as e:
                print(f"❌ Error parsing JSON: {e}")
        else:
            print("❌ Error getting video info:")
            print(result_json.stderr)
            
    except Exception as e:
        print(f"❌ Error: {e}")

def test_download(url, format_selector="best"):
    """Test downloading with a specific format"""
    print(f"\n🧪 Testing download with format: {format_selector}")
    print("=" * 60)
    
    cmd = [
        "yt-dlp",
        "--cookies", "cookies.txt",
        "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "--format", format_selector,
        "--no-write-info-json",
        "--no-write-description",
        "--no-write-thumbnail",
        "--no-write-annotations",
        "--simulate",  # Don't actually download, just simulate
        "-v",  # Verbose output
        url
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        print("Command:", " ".join(cmd))
        print("\nOutput:")
        print(result.stdout)
        
        if result.stderr:
            print("\nErrors/Warnings:")
            print(result.stderr)
            
    except Exception as e:
        print(f"❌ Error testing download: {e}")

def main():
    if len(sys.argv) != 2:
        print("Usage: python3 debug_formats.py <YouTube_URL>")
        print("Example: python3 debug_formats.py 'https://www.youtube.com/watch?v=VIDEO_ID'")
        sys.exit(1)
    
    url = sys.argv[1]
    
    # Check available formats
    check_formats(url)
    
    # Test different format selectors
    format_tests = [
        "best",
        "best[height<=1080]",
        "best[height<=720]",
        "bestvideo+bestaudio",
        "worst"
    ]
    
    for fmt in format_tests:
        test_download(url, fmt)

if __name__ == "__main__":
    main() 