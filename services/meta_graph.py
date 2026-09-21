import requests
import logging

logger = logging.getLogger("MetaGraphService")

GRAPH_API_VERSION = "v19.0"
BASE_URL = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

class MetaGraphService:
    def __init__(self, access_token=None, page_id=None, verify_token="instagram_auto_dm_secret_token"):
        self.access_token = access_token
        self.page_id = page_id
        self.verify_token = verify_token

    def verify_webhook(self, mode, token, challenge):
        """Verifies webhook subscription handshake with Meta."""
        if mode == "subscribe" and token == self.verify_token:
            return challenge
        return None

    def check_is_follower(self, ig_user_id):
        """
        Checks if the Instagram user follows the business account.
        Endpoint: GET /{ig-user-id}?fields=is_user_follow_business
        """
        if not self.access_token or not ig_user_id:
            logger.warning("No access token or user ID provided for follower check.")
            return False, "Missing credentials"

        url = f"{BASE_URL}/{ig_user_id}"
        params = {
            "fields": "is_user_follow_business,name,username",
            "access_token": self.access_token
        }
        try:
            resp = requests.get(url, params=params, timeout=10)
            data = resp.json()
            if resp.status_code == 200:
                is_follower = bool(data.get("is_user_follow_business", False))
                return is_follower, None
            else:
                err_msg = data.get("error", {}).get("message", resp.text)
                logger.error(f"Error checking follower status: {err_msg}")
                return False, err_msg
        except Exception as e:
            logger.error(f"Exception checking follower status: {e}")
            return False, str(e)

    def send_private_reply_dm(self, comment_id, message_text):
        """
        Sends a private reply (DM) to an Instagram comment using Meta's official Private Reply API.
        Endpoint: POST /me/messages or POST /{page-id}/messages
        """
        if not self.access_token:
            return False, "Access token not configured"

        endpoint = f"{BASE_URL}/me/messages"
        params = {"access_token": self.access_token}
        payload = {
            "recipient": {
                "comment_id": str(comment_id)
            },
            "message": {
                "text": message_text
            }
        }
        try:
            resp = requests.post(endpoint, params=params, json=payload, timeout=12)
            data = resp.json()
            if resp.status_code == 200 and "message_id" in data:
                return True, data.get("message_id")
            else:
                err_msg = data.get("error", {}).get("message", resp.text)
                logger.error(f"Error sending private reply: {err_msg}")
                return False, err_msg
        except Exception as e:
            logger.error(f"Exception sending private reply: {e}")
            return False, str(e)

    def send_comment_reply(self, comment_id, reply_text):
        """
        Sends a public reply to an Instagram comment.
        Endpoint: POST /{comment-id}/replies
        """
        if not self.access_token:
            return False, "Access token not configured"

        endpoint = f"{BASE_URL}/{comment_id}/replies"
        params = {"access_token": self.access_token}
        payload = {"message": reply_text}
        try:
            resp = requests.post(endpoint, params=params, json=payload, timeout=10)
            data = resp.json()
            if resp.status_code == 200 and "id" in data:
                return True, data.get("id")
            else:
                err_msg = data.get("error", {}).get("message", resp.text)
                return False, err_msg
        except Exception as e:
            return False, str(e)

    def test_connection(self):
        """Tests validity of the access token and returns account info."""
        if not self.access_token:
            return False, "No access token configured"
        try:
            resp = requests.get(f"{BASE_URL}/me", params={
                "fields": "id,name",
                "access_token": self.access_token
            }, timeout=8)
            data = resp.json()
            if resp.status_code == 200:
                return True, data
            return False, data.get("error", {}).get("message", "Invalid Token")
        except Exception as e:
            return False, str(e)
