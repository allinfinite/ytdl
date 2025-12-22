#!/usr/bin/env python3
"""
Fix YouTube download errors by updating yt-dlp and refreshing cookies
"""

import subprocess
import sys
import os

def update_ytdlp():
    """Update yt-dlp to the latest version"""
    print("🔄 Updating yt-dlp to latest version...")
    try:
        result = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"], 
                              capture_output=True, text=True)
        if result.returncode == 0:
            print("✅ yt-dlp updated successfully")
            
            # Check version
            version_result = subprocess.run(["yt-dlp", "--version"], capture_output=True, text=True)
            if version_result.returncode == 0:
                print(f"📦 Current version: {version_result.stdout.strip()}")
        else:
            print(f"❌ Failed to update yt-dlp: {result.stderr}")
            
    except Exception as e:
        print(f"❌ Error updating yt-dlp: {e}")

def refresh_cookies():
    """Refresh cookies from browser"""
    print("\n🍪 Refreshing cookies from browser...")
    
    browsers = ["chrome", "firefox", "edge", "safari"]
    
    for browser in browsers:
        print(f"Trying to extract cookies from {browser}...")
        try:
            cmd = [
                "yt-dlp",
                "--cookies-from-browser", browser,
                "--cookies", "cookies_new.txt",
                "--no-download",
                "--dump-json",
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0:
                print(f"✅ Successfully extracted cookies from {browser}")
                
                # Replace old cookies file
                if os.path.exists("cookies_new.txt"):
                    if os.path.exists("cookies.txt"):
                        os.rename("cookies.txt", "cookies_backup.txt")
                        print("📁 Backed up old cookies to cookies_backup.txt")
                    
                    os.rename("cookies_new.txt", "cookies.txt")
                    print("🔄 Updated cookies.txt with fresh cookies")
                    return True
            else:
                print(f"❌ Failed to extract from {browser}: {result.stderr}")
                
        except Exception as e:
            print(f"❌ Error with {browser}: {e}")
    
    print("❌ Could not extract cookies from any browser")
    return False

def test_download():
    """Test download with a simple video"""
    print("\n🧪 Testing download with updated setup...")
    
    test_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # Rick Roll for testing
    
    cmd = [
        "yt-dlp",
        "--cookies", "cookies.txt",
        "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "--format", "worst",  # Use worst quality for quick test
        "--no-write-info-json",
        "--no-write-thumbnail",
        "--simulate",  # Don't actually download
        "-v",  # Verbose
        test_url
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Test download successful!")
            print("🎉 YouTube access is working properly")
            return True
        else:
            print("❌ Test download failed:")
            print(result.stderr)
            return False
            
    except Exception as e:
        print(f"❌ Error testing download: {e}")
        return False

def check_formats(url):
    """Check what formats are available for a problematic URL"""
    print(f"\n🔍 Checking formats for problematic URL...")
    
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
            
    except Exception as e:
        print(f"❌ Error: {e}")

def main():
    print("🔧 YouTube Download Error Fixer")
    print("=" * 40)
    
    # Step 1: Update yt-dlp
    update_ytdlp()
    
    # Step 2: Refresh cookies
    cookies_success = refresh_cookies()
    
    # Step 3: Test download
    if cookies_success:
        test_success = test_download()
        
        if test_success:
            print("\n🎉 All fixes applied successfully!")
            print("Your YouTube downloads should now work properly.")
        else:
            print("\n⚠️  Downloads may still have issues.")
            print("You may need to:")
            print("1. Make sure you're logged into YouTube in your browser")
            print("2. Try downloading from a different IP address")
            print("3. Wait a few hours before trying again")
    else:
        print("\n⚠️  Could not refresh cookies automatically.")
        print("Please try:")
        print("1. Make sure you're logged into YouTube in your browser")
        print("2. Use a browser extension to export cookies manually")
        print("3. Check if your browser is supported")
    
    # If user provides a problematic URL, check its formats
    if len(sys.argv) > 1:
        problematic_url = sys.argv[1]
        check_formats(problematic_url)

if __name__ == "__main__":
    main() 