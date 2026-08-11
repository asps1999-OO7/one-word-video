import os
import pickle
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import (
    TEMP_DIR,
    YOUTUBE_CLIENT_SECRET,
    YOUTUBE_SCOPES,
    YOUTUBE_CATEGORY,
    YOUTUBE_PRIVACY,
    INSTAGRAM_USERNAME,
    INSTAGRAM_PASSWORD,
)


# ── YouTube ─────────────────────────────────────────────────────

def _youtube_auth() -> Credentials:
    token_path = TEMP_DIR / "youtube_token.pickle"
    creds = None

    if token_path.exists():
        with open(token_path, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not Path(YOUTUBE_CLIENT_SECRET).exists():
                print(
                    "\n  YouTube OAuth requires a client_secret.json file.\n"
                    "  1. Go to https://console.cloud.google.com/\n"
                    "  2. Create a project → Enable YouTube Data API v3\n"
                    "  3. Credentials → OAuth 2.0 Client IDs → Desktop app\n"
                    "  4. Download JSON and save as 'client_secret.json'\n"
                )
                return None
            flow = InstalledAppFlow.from_client_secrets_file(
                YOUTUBE_CLIENT_SECRET, YOUTUBE_SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open(token_path, "wb") as f:
            pickle.dump(creds, f)

    return creds


def upload_youtube(video_path: Path, script: dict, schedule_time: str = None) -> str | None:
    creds = _youtube_auth()
    if not creds:
        return None

    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": script.get("title", "Daily Motivation"),
            "description": script.get("description", ""),
            "tags": [t.strip() for t in script.get("tags", "").split(",") if t.strip()],
            "categoryId": YOUTUBE_CATEGORY,
        },
        "status": {
            "privacyStatus": YOUTUBE_PRIVACY,
        },
    }

    if schedule_time:
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = schedule_time

    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True)

    request = youtube.videos().insert(
        part=",".join(body.keys()),
        body=body,
        media_body=media,
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  Uploaded {int(status.progress() * 100)}%")

    video_id = response.get("id")
    print(f"  Uploaded to YouTube: https://youtu.be/{video_id}")
    return video_id


# ── Instagram (Meta Graph API — official, no bot detection) ────

META_API_VERSION = "v22.0"
META_API_BASE = f"https://graph.facebook.com/{META_API_VERSION}"


def _upload_to_temp_host(filepath: Path) -> str | None:
    """Upload video to uguu.se so Meta's servers can download it."""
    import requests as req

    try:
        print("    Uploading to uguu.se...")
        with open(filepath, "rb") as f:
            r = req.post(
                "https://uguu.se/upload",
                files={"files[]": f},
                timeout=300,
            )
        r.raise_for_status()
        data = r.json()
        if data.get("success") and data.get("files"):
            url = data["files"][0]["url"]
            print(f"    Hosted at {url} ({data['files'][0]['size']//1024}KB)")
            return url
        print(f"    uguu.se upload failed: {data}")
    except Exception as e:
        print(f"    uguu.se: {e}")

    return None


def _get_ig_user_id(access_token: str) -> str | None:
    """Derive the Instagram Business/Creator account ID from the Facebook Page."""
    import requests as req
    r = req.get(
        f"{META_API_BASE}/me/accounts",
        params={"access_token": access_token},
    )
    r.raise_for_status()
    pages = r.json().get("data", [])
    if not pages:
        print("  No Facebook Pages found. Create one and link your Instagram.")
        return None
    page = pages[0]
    r2 = req.get(
        f"{META_API_BASE}/{page['id']}",
        params={
            "fields": "instagram_business_account{id,username}",
            "access_token": page["access_token"],
        },
    )
    r2.raise_for_status()
    ig = r2.json().get("instagram_business_account")
    if not ig:
        print(
            "  Instagram account not linked to your Facebook Page.\n"
            "  In Instagram: Settings → Account → Switch to Professional → Creator.\n"
            "  Then link to your Facebook Page."
        )
        return None
    return ig["id"]


def upload_instagram(video_path: Path, caption_text: str) -> bool:
    access_token = os.getenv("META_ACCESS_TOKEN", "")
    ig_user_id = os.getenv("META_IG_USER_ID", "")

    # Try Meta Graph API first
    if access_token and ig_user_id:
        import requests as req
        import time

        print("  Uploading video to temporary public host...")
        video_url = _upload_to_temp_host(video_path)
        if video_url:
            try:
                print("  Creating Instagram Reel container...")
                r = req.post(
                    f"{META_API_BASE}/{ig_user_id}/media",
                    params={
                        "media_type": "REELS",
                        "video_url": video_url,
                        "caption": caption_text,
                        "access_token": access_token,
                    },
                )
                r.raise_for_status()
                container_id = r.json()["id"]

                print("  Processing...")
                for _ in range(30):
                    r = req.get(
                        f"{META_API_BASE}/{container_id}",
                        params={"fields": "status_code", "access_token": access_token},
                    )
                    r.raise_for_status()
                    status = r.json().get("status_code")
                    if status == "FINISHED":
                        print("  Publishing Reel...")
                        r = req.post(
                            f"{META_API_BASE}/{ig_user_id}/media_publish",
                            params={"creation_id": container_id, "access_token": access_token},
                        )
                        r.raise_for_status()
                        media_id = r.json()["id"]
                        print(f"  ✅ Published to Instagram Reels! (media ID: {media_id})")
                        return True
                    if status == "ERROR":
                        print(f"  Meta API processing error: {r.json().get('status', 'unknown')}")
                        break
                    time.sleep(3)
            except Exception as e:
                print(f"  Meta API error: {e}")
        else:
            print("  Failed to host video.")
    else:
        print("  Meta API credentials not configured.")

    # Fallback to Playwright web automation
    print("  Trying web automation...")
    if _upload_instagram_playwright(video_path, caption_text):
        return True

    # Final fallback: instagrapi
    print("  Trying instagrapi...")
    return _upload_instagram_instagrapi(video_path, caption_text)


# ── Instagram fallback (instagrapi) ────────────────────────────

def _upload_instagram_instagrapi(video_path: Path, caption_text: str) -> bool:
    if not INSTAGRAM_USERNAME or not INSTAGRAM_PASSWORD:
        print(
            "\n  Instagram upload requires either:\n"
            "    1. META_ACCESS_TOKEN + META_IG_USER_ID in .env (recommended), or\n"
            "    2. INSTAGRAM_USERNAME + INSTAGRAM_PASSWORD in .env\n"
        )
        return False

    try:
        from instagrapi import Client
        from instagrapi.exceptions import ChallengeRequired

        session_file = TEMP_DIR / "instagram_session.json"
        cl = Client()
        if session_file.exists():
            try:
                cl.load_settings(session_file)
            except Exception:
                pass

        cl.login(INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD)
        cl.dump_settings(session_file)
        cl.clip_upload(str(video_path), caption_text)
        print("  ✅ Uploaded to Instagram Reels (via instagrapi)")
        return True
    except ChallengeRequired:
        print("  Instagram requires a security challenge. Complete it in the app first.")
        return False
    except ImportError:
        print("  instagrapi not installed. Run: pip install instagrapi")
        return False
    except Exception as e:
        print(f"  Instagram upload failed: {e}")
        return False


# ── Instagram web upload via Playwright ───────────────────────────

def _login_and_save_cookies(username: str, password: str,
                            fb_email: str = "", fb_password: str = "") -> bool:
    """Log into Instagram via Playwright and save cookies for reuse.
    
    Handles both Instagram password login and Facebook SSO login.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  Install playwright: pip install playwright && python3 -m playwright install chromium")
        return False

    cookie_path = TEMP_DIR / "instagram_cookies.json"
    print("  Opening browser to log into Instagram...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.goto("https://www.instagram.com/accounts/login/")
        page.wait_for_timeout(3000)

        # Try Instagram password login first
        try:
            page.fill('input[name="username"]', username)
            page.fill('input[name="password"]', password)
            page.click('button[type="submit"]')
            page.wait_for_timeout(5000)
        except Exception:
            pass

        # Check if login succeeded
        if "login" in page.url.lower():
            # Try Facebook login if credentials provided
            if fb_email and fb_password:
                print("  Trying Facebook login...")
                try:
                    page.click('button:has-text("Log in with Facebook")')
                    page.wait_for_timeout(3000)
                    page.fill('input[name="email"]', fb_email)
                    page.fill('input[name="pass"]', fb_password)
                    page.click('button[name="login"]')
                    page.wait_for_timeout(8000)
                except Exception as e:
                    print(f"  Facebook login attempt failed: {e}")

        # If still on login page, wait for manual completion
        if "login" in page.url.lower():
            print("  Complete login manually in the browser window...")
            print("  (You have 90 seconds)")
            try:
                page.wait_for_url("https://www.instagram.com/", timeout=90000)
            except Exception:
                pass

        if "login" in page.url.lower():
            print("  Login still failed.")
            browser.close()
            return False

        # Save cookies for reuse
        cookies = context.cookies()
        import json
        with open(cookie_path, "w") as f:
            json.dump(cookies, f)
        print(f"  ✅ Cookies saved to {cookie_path}")
        browser.close()
        return True


def _upload_instagram_playwright(video_path: Path, caption_text: str) -> bool:
    """Upload a Reel to Instagram via Playwright web automation."""
    try:
        from playwright.sync_api import sync_playwright, TimeoutError
    except ImportError:
        print("  Install playwright: pip install playwright && python3 -m playwright install chromium")
        return False

    from config import INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD
    cookie_path = TEMP_DIR / "instagram_cookies.json"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(viewport={"width": 1280, "height": 800})

        # Load saved cookies if available
        import json
        if cookie_path.exists():
            with open(cookie_path) as f:
                cookies = json.load(f)
            context.add_cookies(cookies)
        else:
            if not INSTAGRAM_USERNAME or not INSTAGRAM_PASSWORD:
                print("  Set INSTAGRAM_USERNAME/PASSWORD in .env")
                browser.close()
                return False
            if not _login_and_save_cookies(INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD):
                browser.close()
                return False
            # Reload with cookies
            with open(cookie_path) as f:
                cookies = json.load(f)
            context.add_cookies(cookies)

        page = context.new_page()
        page.goto("https://www.instagram.com/")
        page.wait_for_timeout(3000)

        # Check if we're logged in
        if "login" in page.url.lower():
            print("  Session expired. Re-logging in...")
            if not _login_and_save_cookies(INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD):
                browser.close()
                return False
            with open(cookie_path) as f:
                cookies = json.load(f)
            context.add_cookies(cookies)
            page.goto("https://www.instagram.com/")
            page.wait_for_timeout(3000)

        print("  Logged in. Navigating to create reel...")
        page.goto("https://www.instagram.com/reels/new/")
        page.wait_for_timeout(3000)

        # Upload video file
        file_input = page.query_selector('input[type="file"]')
        if not file_input:
            print("  File input not found")
            browser.close()
            return False

        print("  Uploading video...")
        file_input.set_input_files(str(video_path.absolute()))
        page.wait_for_timeout(5000)

        # Wait for upload to complete and caption field to appear
        try:
            page.wait_for_selector('div[role="textbox"]', timeout=30000)
        except TimeoutError:
            print("  Caption field not found after upload")
            browser.close()
            return False

        # Enter caption
        caption_field = page.query_selector('div[role="textbox"]')
        caption_field.fill(caption_text)
        page.wait_for_timeout(2000)

        # Click Share
        share_btn = page.query_selector('div[role="button"]:has-text("Share")')
        if not share_btn:
            # Try alternative button
            share_btn = page.query_selector('button:has-text("Share")')

        if share_btn:
            share_btn.click()
            print("  Shared!")
            page.wait_for_timeout(5000)
        else:
            print("  Share button not found")
            browser.close()
            return False

        browser.close()
        print("  ✅ Published to Instagram Reels! (via web)")
        return True


def _setup_instagram():
    """Interactive helper to discover IG user ID from a Meta access token."""
    import requests as req

    token = input("Paste your Meta Access Token: ").strip()
    if not token:
        print("No token provided.")
        return

    print("\nFetching Facebook Pages...")
    r = req.get(
        f"{META_API_BASE}/me/accounts",
        params={"access_token": token},
    )
    r.raise_for_status()
    pages = r.json().get("data", [])
    if not pages:
        print("No Facebook Pages found.")
        return

    print(f"Found {len(pages)} page(s). Checking for linked Instagram...")
    for page in pages:
        r2 = req.get(
            f"{META_API_BASE}/{page['id']}",
            params={
                "fields": "instagram_business_account{id,username}",
                "access_token": page["access_token"],
            },
        )
        r2.raise_for_status()
        ig = r2.json().get("instagram_business_account")
        if ig:
            print(f"\n  ✅ Found Instagram account: @{ig['username']}")
            print(f"     IG User ID: {ig['id']}")
            print(f"\n  Add these to your .env file:")
            print(f"  META_ACCESS_TOKEN={token}")
            print(f"  META_IG_USER_ID={ig['id']}")
            return

    print("No Instagram account linked. See setup guide above.")
