#!/usr/bin/env python3
"""
Cookie update helper for YouTube downloads
This script helps extract fresh cookies from your browser to avoid YouTube bot detection.
"""

import subprocess
import os
import sys

def extract_cookies_from_browser():
    """Extract cookies from Chrome browser"""
    print("Extracting cookies from Chrome browser...")
    
    try:
        # Try to extract cookies using yt-dlp's built-in browser extraction
        cmd = [
            "yt-dlp",
            "--cookies-from-browser", "chrome",
            "--dump-json",
            "--no-download",
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # Test video
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Successfully extracted cookies from Chrome!")
            return True
        else:
            print(f"❌ Failed to extract cookies: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"❌ Error extracting cookies: {e}")
        return False

def update_cookies_file():
    """Update the cookies.txt file with fresh cookies"""
    print("Updating cookies.txt file...")
    
    try:
        # Use yt-dlp to extract and save cookies
        cmd = [
            "yt-dlp",
            "--cookies-from-browser", "chrome",
            "--cookies", "cookies.txt",
            "--no-download",
            "--dump-json",
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Successfully updated cookies.txt!")
            return True
        else:
            print(f"❌ Failed to update cookies: {result.stderr}")
            # Try Firefox as fallback
            print("Trying Firefox as fallback...")
            cmd[1] = "--cookies-from-browser"
            cmd[2] = "firefox"
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                print("✅ Successfully updated cookies.txt from Firefox!")
                return True
            else:
                print(f"❌ Firefox also failed: {result.stderr}")
                return False
                
    except Exception as e:
        print(f"❌ Error updating cookies: {e}")
        return False

def main():
    print("🍪 YouTube Cookie Updater")
    print("=" * 30)
    
    if not os.path.exists("cookies.txt"):
        print("No existing cookies.txt found. Creating new one...")
    else:
        print("Found existing cookies.txt. Updating...")
        
    if update_cookies_file():
        print("\n🎉 Cookies updated successfully!")
        print("Your YouTube downloads should now work without bot detection errors.")
    else:
        print("\n❌ Failed to update cookies.")
        print("Please try one of these alternatives:")
        print("1. Export cookies manually from your browser")
        print("2. Use a browser extension to export cookies")
        print("3. Make sure you're logged into YouTube in your browser")

if __name__ == "__main__":
    main() 