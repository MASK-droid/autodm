import os
import time
import logging
from threading import Thread

logger = logging.getLogger("BrowserLoginService")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
PROFILE_DIR = os.path.join(DATA_DIR, "ig_browser_profile")
os.makedirs(PROFILE_DIR, exist_ok=True)

class BrowserLoginService:
    def __init__(self):
        self.is_running = False
        self.status = "idle"  # idle, in_progress, success, error, cancelled
        self.status_message = "Ready"
        self.error_message = None
        self.captured_username = None
        self.profile_dir = PROFILE_DIR

    def get_status(self):
        profile_has_data = os.path.exists(self.profile_dir) and len(os.listdir(self.profile_dir)) > 0
        return {
            "is_running": self.is_running,
            "status": self.status,
            "message": self.status_message,
            "error": self.error_message,
            "username": self.captured_username,
            "dedicated_profile_exists": profile_has_data,
            "profile_path": self.profile_dir
        }

    def cancel_login(self):
        self.is_running = False
        self.status = "cancelled"
        self.status_message = "Login cancelled by user."
        return True, "Cancelled"

    def start_login(self, direct_service, automation_engine):
        if self.is_running:
            return False, "Browser login is already in progress. Please check the open browser window."

        self.is_running = True
        self.status = "in_progress"
        self.status_message = "Opening dedicated Instagram login window..."
        self.error_message = None
        self.captured_username = None

        def _worker():
            success = False
            try:
                success = self._run_dedicated_browser(direct_service, automation_engine)
            except Exception as e:
                logger.error(f"Dedicated browser login failed: {e}")
                self.status = "error"
                self.error_message = f"Could not launch browser: {e}"
                self.status_message = f"Error: {e}"

            self.is_running = False

        thread = Thread(target=_worker, daemon=True)
        thread.start()
        return True, "Dedicated Instagram browser window opening! Please log in on that window."

    def _run_dedicated_browser(self, direct_service, automation_engine):
        """Use Selenium with dedicated persistent profile directory for 100% isolated session."""
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
        except ImportError:
            raise RuntimeError("Selenium is not installed in this environment. Run: pip install selenium")

        import platform
        is_linux = platform.system().lower() == "linux"
        has_display = bool(os.environ.get("DISPLAY"))

        if is_linux and not has_display:
            raise RuntimeError(
                "This server is a headless Linux VPS (no graphical display monitor). "
                "A desktop pop-up window can only open on a local PC. "
                "On this cloud VPS, please use Option 2 (Username & Password) or Option 3 (Session ID Cookie) to connect your 24/7 account directly!"
            )

        chrome_paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium-browser",
            "/usr/bin/chromium"
        ]
        chrome_exe = None
        for p in chrome_paths:
            if os.path.exists(p):
                chrome_exe = p
                break

        options = Options()
        if chrome_exe:
            options.binary_location = chrome_exe

        # Crucial: Use dedicated profile directory completely separate from personal Chrome
        options.add_argument(f"--user-data-dir={self.profile_dir}")
        options.add_argument("--window-size=920,780")
        options.add_argument("--window-position=200,100")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--no-first-run")
        options.add_argument("--no-default-browser-check")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        logger.info(f"Launching isolated Chrome instance with profile dir: {self.profile_dir}")
        self.status_message = "Opening dedicated Instagram browser window..."

        driver = None
        try:
            driver = webdriver.Chrome(options=options)
            driver.get("https://www.instagram.com/")

            self.status_message = "Instagram window opened! Log in with your account in the browser window..."

            session_id = None
            start_time = time.time()
            timeout_seconds = 300  # 5 minutes

            while time.time() - start_time < timeout_seconds and self.is_running:
                try:
                    # Check if user closed the window manually
                    _ = driver.title
                except Exception:
                    logger.warning("Browser window was closed by user")
                    break

                try:
                    cookies = driver.get_cookies()
                    for c in cookies:
                        if c.get("name") == "sessionid" and c.get("value"):
                            session_id = c["value"]
                            break
                except Exception:
                    pass

                if session_id:
                    logger.info("Captured sessionid from dedicated browser profile!")
                    self.status_message = "Login detected! Saving session and connecting..."
                    # Allow 2 seconds for browser cookies/storage to flush to disk
                    time.sleep(2)
                    break

                time.sleep(1.5)

            try:
                driver.quit()
            except Exception:
                pass

            if session_id:
                return self._connect_with_session(session_id, direct_service, automation_engine)
            else:
                if self.is_running:
                    self.status = "cancelled"
                    self.status_message = "Login timed out or window was closed before completing login."
                return False

        except Exception as e:
            if driver:
                try:
                    driver.quit()
                except Exception:
                    pass
            raise e

    def _connect_with_session(self, session_id, direct_service, automation_engine):
        """Common method to connect Instagram using a captured session ID."""
        from database import update_settings

        self.status_message = "Session captured! Initializing 24/7 background worker..."
        logger.info(f"Connecting with captured sessionid ({len(session_id)} chars)...")

        ok, msg = direct_service.login_with_session_id(session_id)
        if ok:
            self.status = "success"
            self.captured_username = direct_service.username
            self.status_message = f"Connected successfully as @{direct_service.username}! 24/7 background monitor running."
            update_settings({
                "ig_username": direct_service.username or "",
                "ig_session_valid": "1"
            })
            direct_service.start_comment_monitor(automation_engine)
            logger.info(f"Successfully connected as @{direct_service.username} and started background monitor.")
            return True
        else:
            self.status = "error"
            self.error_message = f"Could not authenticate session: {msg}"
            self.status_message = self.error_message
            logger.error(f"Session authentication failed: {msg}")
            return False

browser_login_service = BrowserLoginService()
