import os
import time
import random
import json
import logging
from threading import Thread

logger = logging.getLogger("DirectSessionService")

SESSION_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ig_session.json")

class DirectSessionService:
    def __init__(self):
        self.client = None
        self.is_connected = False
        self.username = None
        self.user_id = None
        self.last_error = None
        self._init_client()

    def _init_client(self):
        try:
            from instagrapi import Client
            self.client = Client()
            self.client.delay_range = [2, 5]
            # Try to restore session if exists
            if os.path.exists(SESSION_FILE):
                try:
                    self.client.load_settings(SESSION_FILE)
                    self.user_id = self.client.user_id
                    try:
                        from database import get_setting
                        saved_u = get_setting("ig_username")
                        if saved_u:
                            self.username = saved_u
                        elif self.user_id:
                            self.username = self.client.username_from_user_id(self.user_id)
                    except Exception:
                        pass

                    # Soft health check - do NOT aggressively delete session if network has a temporary blip
                    try:
                        self.client.get_timeline_feed()
                        self.is_connected = True
                        logger.info(f"Restored Instagram session for @{self.username} from local storage successfully.")
                    except Exception as verify_err:
                        err_text = str(verify_err).lower()
                        if any(k in err_text for k in ["login_required", "user_has_logged_out", "checkpoint"]):
                            logger.warning(f"Saved session expired ({verify_err}). Resetting clean client.")
                            self.is_connected = False
                            if os.path.exists(SESSION_FILE):
                                try:
                                    os.remove(SESSION_FILE)
                                except Exception:
                                    pass
                            self.client = Client()
                            self.client.delay_range = [2, 5]
                        else:
                            # Transient network issue / rate limit / temporary timeout -> keep session intact!
                            logger.warning(f"Session test check had temporary notice ({verify_err}), keeping session loaded.")
                            self.is_connected = True
                except Exception as e:
                    logger.warning(f"Could not parse saved session settings ({e}).")
                    self.is_connected = False
        except ImportError:
            logger.error("instagrapi library is not installed.")
            self.client = None

    def login_with_credentials(self, username, password, verification_code=None):
        """Login using Instagram username & password, with optional 2FA code."""
        from instagrapi import Client
        # If this is a fresh login (not submitting 2FA code), ensure a clean client without old dead cookies
        if not verification_code or not self.client:
            self.client = Client()
            self.client.delay_range = [2, 5]
            self.client.request_timeout = 20

        clean_username = str(username).strip().lstrip("@")

        # Reject email addresses because Instagram mobile CAA API fails on emails
        if "@" in clean_username:
            suggested = clean_username.split("@")[0].strip()
            return False, f"Email address detected ('{clean_username}'). Instagram API requires your Instagram Username / Handle (e.g. '{suggested}'), NOT your email address. Please enter your Instagram handle."

        try:
            from instagrapi import exceptions
            self.username = clean_username
            if verification_code:
                # 2FA challenge resolution
                self.client.login(clean_username, password, verification_code=str(verification_code).strip())
            else:
                self.client.login(clean_username, password)
                
            self.client.dump_settings(SESSION_FILE)
            self.is_connected = True
            self.user_id = self.client.user_id
            self.last_error = None
            return True, f"Logged in successfully as @{clean_username}"
        except Exception as e:
            err_str = str(e)
            err_name = type(e).__name__
            logger.error(f"Login failed for {clean_username}: [{err_name}] {err_str}")

            if "TwoFactorRequired" in err_name or "two-factor" in err_str.lower() or "checkpoint" in err_str.lower():
                return False, "2FA_REQUIRED: Two-Factor Authentication required. Please enter your 6-digit code."

            # Network / connection / proxy block from cloud IP
            if any(k in err_str.lower() for k in ["connection", "timeout", "timed out", "max retries", "proxy", "blocked", "reset by peer", "refused", "eof"]):
                clean_msg = (
                    "Instagram security blocked raw password authentication from this cloud server IP (AWS Datacenter). "
                    "Please use Option 2: Session ID Cookie above to connect your account directly in 30 seconds!"
                )
                self.is_connected = False
                self.last_error = clean_msg
                return False, clean_msg

            # Translate Instagram's misleading legacy fallback error
            if "out of date" in err_str.lower() or "needs_upgrade" in err_str.lower():
                clean_msg = (
                    "Instagram rejected the login credentials. "
                    "Please check: 1) Ensure you entered your exact Instagram Handle (e.g. @" + clean_username + ", NOT your email address), "
                    "2) Ensure your password is correct, and "
                    "3) If Instagram prompted you on your mobile phone, open the Instagram app and tap 'This Was Me' to approve this login."
                )
                self.is_connected = False
                self.last_error = clean_msg
                return False, clean_msg

            if "bad password" in err_str.lower() or "badpassword" in err_name.lower():
                clean_msg = "Incorrect Instagram password. Please double check your password and try again."
                self.is_connected = False
                self.last_error = clean_msg
                return False, clean_msg

            if "user_has_logged_out" in err_str.lower() or "logout_reason" in err_str.lower():
                clean_msg = "Session was flagged as logged out. Old session cleared. Please click 'Connect 24/7 Account' once more to connect freshly."
                self.is_connected = False
                self.last_error = clean_msg
                return False, clean_msg

            self.is_connected = False
            self.last_error = err_str
            return False, err_str

    def login_with_session_id(self, session_id):
        """Login using browser sessionid cookie (zero challenge method)."""
        from instagrapi import Client
        self.client = Client()
        self.client.delay_range = [2, 5]
        if os.path.exists(SESSION_FILE):
            try:
                os.remove(SESSION_FILE)
            except Exception:
                pass
        try:
            import urllib.parse
            clean_session_id = session_id.strip()
            try:
                self.client.login_by_sessionid(clean_session_id)
            except Exception as e_initial:
                unquoted = urllib.parse.unquote(clean_session_id)
                if unquoted != clean_session_id:
                    self.client.login_by_sessionid(unquoted)
                else:
                    raise e_initial
            self.client.dump_settings(SESSION_FILE)
            self.is_connected = True
            self.user_id = self.client.user_id
            self.username = self.client.username_from_user_id(self.user_id)
            self.last_error = None
            return True, f"Session active for @{self.username}"
        except Exception as e:
            self.is_connected = False
            self.last_error = str(e)
            logger.error(f"Session ID login failed: {e}")
            return False, str(e)

    def check_is_follower(self, commenter_username, commenter_id=None):
        """
        Checks if commenter follows the connected account.
        Queries friendship status or checks followers.
        """
        if not self.is_connected or not self.client:
            logger.warning("Direct session not connected.")
            return False, "Not connected"

        try:
            target_user_id = commenter_id
            if not target_user_id:
                target_user_id = self.client.user_id_from_username(commenter_username)

            if not target_user_id:
                return False, f"User {commenter_username} not found"

            # Check friendship status
            # user_friendship returns object with 'followed_by' (whether that user follows you)
            friendship = self.client.user_friendship(target_user_id)
            is_follower = getattr(friendship, "followed_by", False)
            return bool(is_follower), None
        except Exception as e:
            logger.error(f"Error checking follower friendship for {commenter_username}: {e}")
            # Fallback: check my followers list
            try:
                followers = self.client.search_followers(self.user_id, query=commenter_username)
                found = any(f.username.lower() == commenter_username.lower() for f in followers)
                return found, None
            except Exception as e2:
                return False, str(e2)

    def send_direct_message(self, target_username_or_id, text, min_delay=3, max_delay=7):
        """
        Sends a Direct Message with randomized humanized delay.
        """
        if not self.is_connected or not self.client:
            return False, "Direct session not connected"

        try:
            # Human-like delay before sending
            delay = random.uniform(float(min_delay), float(max_delay))
            time.sleep(delay)

            target_id = target_username_or_id
            if isinstance(target_username_or_id, str) and not target_username_or_id.isdigit():
                target_id = self.client.user_id_from_username(target_username_or_id)

            resp = self.client.direct_send(text, user_ids=[int(target_id)])
            return True, getattr(resp, "id", "sent")
        except Exception as e:
            logger.error(f"Failed to send DM to {target_username_or_id}: {e}")
            return False, str(e)

    def reply_to_comment(self, media_id, comment_id, text):
        """Replies publicly to a comment on a media post or reel."""
        if not self.is_connected or not self.client:
            return False, "Direct session not connected"
        try:
            resp = self.client.media_comment(str(media_id), text, replied_to_comment_id=str(comment_id))
            return True, getattr(resp, "pk", "sent")
        except Exception as e:
            logger.error(f"Failed to post public reply to comment {comment_id}: {e}")
            return False, str(e)

    def get_status(self):
        return {
            "connected": self.is_connected,
            "username": self.username,
            "user_id": self.user_id,
            "error": self.last_error,
            "monitor_running": getattr(self, "_monitor_running", False),
            "last_check": getattr(self, "last_monitor_check", None),
            "session_file_exists": os.path.exists(SESSION_FILE)
        }

    def logout(self):
        logger.info(f"Logging out Instagram session for user @{self.username}...")
        self._monitor_running = False
        self.is_connected = False
        self.username = None
        self.user_id = None
        self.last_error = None

        # Cleanly remove session file from disk
        if os.path.exists(SESSION_FILE):
            try:
                os.remove(SESSION_FILE)
                logger.info(f"Deleted Instagram session file: {SESSION_FILE}")
            except Exception as e:
                logger.warning(f"Failed to delete {SESSION_FILE}: {e}")
                try:
                    with open(SESSION_FILE, "w") as f:
                        f.write("{}")
                except Exception:
                    pass

        # Reset instagrapi client instance so no auth cookies remain in memory
        if self.client:
            try:
                self.client.logout()
            except Exception:
                pass
            self.client = None

        self._init_client()
        logger.info("Instagram session completely disconnected and client reset.")
        return True

    def start_comment_monitor(self, automation_engine, poll_interval=30):
        """Starts a background worker to check new comments on recent posts/reels and trigger auto-DM."""
        if getattr(self, "_monitor_running", False):
            logger.info("Instagram comment monitor is already running in background.")
            return

        self._monitor_running = True
        self.last_monitor_check = None

        def _worker():
            import datetime
            logger.info(f"Live Instagram comment monitor started. Polling posts every {poll_interval}s...")
            consecutive_failures = 0
            while self._monitor_running:
                try:
                    if self.is_connected and self.client and self.user_id:
                        from database import is_comment_processed, mark_comment_processed
                        self.last_monitor_check = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                        # Fetch recent 10 posts / reels
                        medias = self.client.user_medias(self.user_id, amount=10)
                        consecutive_failures = 0

                        for media in medias:
                            comments = self.client.media_comments(media.id, amount=25)
                            for comment in comments:
                                comment_id = str(comment.pk)
                                if is_comment_processed(comment_id):
                                    continue

                                # Skip own comments
                                if self.username and comment.user.username.lower() == self.username.lower():
                                    mark_comment_processed(comment_id)
                                    continue

                                logger.info(f"Real comment detected on post {media.id} from @{comment.user.username}: '{comment.text}'")
                                mark_comment_processed(comment_id)

                                # Dispatch through automation engine
                                automation_engine.process_incoming_comment(
                                    commenter_username=comment.user.username,
                                    commenter_id=str(comment.user.pk),
                                    comment_text=comment.text,
                                    comment_id=comment_id,
                                    post_id=str(media.id),
                                    engine_override="direct_session"
                                )
                except Exception as e:
                    err_str = str(e).lower()
                    logger.error(f"Comment monitor error: {e}")
                    if any(k in err_str for k in ["login_required", "user_has_logged_out", "logout_reason", "checkpoint"]):
                        logger.warning("Instagram reported user has logged out. Attempting auto-relogin if credentials exist...")
                        self.is_connected = False
                        self.last_error = "Instagram session expired. Attempting auto-relogin..."
                        relogin_ok = self.try_auto_relogin()
                        if relogin_ok:
                            logger.info("Auto-relogin successful! Resuming comment monitor.")
                            consecutive_failures = 0
                            continue
                        else:
                            from database import update_settings
                            update_settings({"ig_session_valid": "0"})
                            self.last_error = "Instagram session expired or logged out. Please reconnect your account."
                    else:
                        consecutive_failures += 1
                        if consecutive_failures > 3:
                            logger.warning(f"Multiple consecutive monitor warnings ({consecutive_failures}). Pausing briefly...")
                            time.sleep(min(poll_interval * 2, 120))

                time.sleep(poll_interval)

        thread = Thread(target=_worker, daemon=True)
        thread.start()
        logger.info("Instagram comment monitor background thread successfully started!")

    def try_auto_relogin(self):
        """Attempts background re-authentication using saved credentials if available."""
        try:
            from database import get_setting, update_settings
            u = get_setting("ig_username")
            p = get_setting("ig_password")
            if u and p:
                logger.info(f"Attempting automatic background re-login for @{u}...")
                ok, msg = self.login_with_credentials(u, p)
                if ok:
                    update_settings({"ig_session_valid": "1"})
                    return True
                else:
                    logger.warning(f"Background auto-relogin failed for @{u}: {msg}")
        except Exception as e:
            logger.error(f"Error during auto-relogin: {e}")
        return False

