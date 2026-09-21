import os
import json
import logging
from flask import Flask, request, jsonify, render_template, send_from_directory, session, redirect
from flask_cors import CORS

from database import (
    init_db, get_campaigns, get_campaign, create_campaign,
    update_campaign, toggle_campaign, delete_campaign,
    get_logs, clear_logs, get_stats, get_all_settings,
    update_settings, get_setting, get_active_universal_campaign,
    update_universal_dm_message
)
from services.automation_engine import automation_engine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("InstaAutoDM")

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("SECRET_KEY", "autodm_admin_secret_key_2026")
CORS(app)

# Initialize Database
init_db()

# Auto-start comment monitor if direct session is already connected
if automation_engine.direct_service.is_connected:
    automation_engine.direct_service.start_comment_monitor(automation_engine)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "app": "InstaAutoDM-Studio", "version": "1.0.0"})

# ----------------- META WEBHOOKS -----------------
@app.route("/api/webhook", methods=["GET"])
def meta_webhook_verify():
    """
    Handles Meta's Webhook verification challenge.
    Meta makes a GET request with hub.mode, hub.verify_token, and hub.challenge
    """
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    verified_challenge = automation_engine.meta_service.verify_webhook(mode, token, challenge)
    if verified_challenge:
        logger.info("Meta Webhook verification handshake successful!")
        return verified_challenge, 200
    
    logger.warning(f"Meta Webhook verification failed. Token received: {token}")
    return "Verification failed", 403

@app.route("/api/webhook", methods=["POST"])
def meta_webhook_event():
    """
    Handles incoming Instagram comment events sent by Meta's Webhook.
    """
    data = request.get_json(silent=True)
    if not data:
        return "Invalid payload", 400

    logger.info(f"Received webhook payload: {json.dumps(data)[:200]}")

    # Process Instagram Webhook entries
    if data.get("object") in ["instagram", "page"]:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                field = change.get("field")
                value = change.get("value", {})

                # Listen to comment events
                if field in ["comments", "live_comments"]:
                    comment_id = value.get("id")
                    text = value.get("text", "")
                    from_user = value.get("from", {})
                    commenter_id = from_user.get("id")
                    commenter_username = from_user.get("username", "")
                    media = value.get("media", {})
                    post_id = media.get("id")

                    # Avoid replying to self if bot posted the comment
                    current_ig_user = get_setting("ig_username", "")
                    if commenter_username and commenter_username.lower() == current_ig_user.lower():
                        continue

                    if commenter_username and text and comment_id:
                        automation_engine.process_incoming_comment(
                            commenter_username=commenter_username,
                            commenter_id=commenter_id,
                            comment_text=text,
                            comment_id=comment_id,
                            post_id=post_id,
                            engine_override="meta_api"
                        )

    return "EVENT_RECEIVED", 200

# ----------------- CAMPAIGNS API -----------------
@app.route("/api/campaigns", methods=["GET"])
def list_campaigns():
    return jsonify(get_campaigns())

@app.route("/api/campaigns", methods=["POST"])
def add_campaign():
    data = request.get_json() or {}
    if not data.get("name") or not data.get("dm_message"):
        return jsonify({"error": "Campaign name and DM message are required"}), 400
    campaign = create_campaign(data)
    return jsonify(campaign), 201

@app.route("/api/campaigns/<int:campaign_id>", methods=["PUT"])
def edit_campaign(campaign_id):
    data = request.get_json() or {}
    campaign = update_campaign(campaign_id, data)
    if not campaign:
        return jsonify({"error": "Campaign not found"}), 404
    return jsonify(campaign)

@app.route("/api/campaigns/<int:campaign_id>/toggle", methods=["POST"])
def toggle_campaign_active(campaign_id):
    campaign = toggle_campaign(campaign_id)
    if not campaign:
        return jsonify({"error": "Campaign not found"}), 404
    return jsonify(campaign)

@app.route("/api/campaigns/<int:campaign_id>", methods=["DELETE"])
def remove_campaign(campaign_id):
    delete_campaign(campaign_id)
    return jsonify({"success": True})

# ----------------- STATS & LOGS API -----------------
@app.route("/api/stats", methods=["GET"])
def get_dashboard_stats():
    return jsonify(get_stats())

@app.route("/api/logs", methods=["GET"])
def list_logs():
    limit = int(request.args.get("limit", 100))
    return jsonify(get_logs(limit=limit))

@app.route("/api/logs/clear", methods=["POST"])
def clear_all_logs():
    clear_logs()
    return jsonify({"success": True})

# ----------------- SETTINGS API -----------------
@app.route("/api/settings", methods=["GET"])
def read_settings():
    settings = get_all_settings()
    # Mask secret tokens for safety in UI
    masked = dict(settings)
    if masked.get("meta_access_token"):
        tok = masked["meta_access_token"]
        masked["meta_access_token_preview"] = tok[:6] + "..." + tok[-4:] if len(tok) > 10 else "***"
    return jsonify(masked)

@app.route("/api/settings", methods=["POST"])
def save_settings():
    data = request.get_json() or {}
    update_settings(data)
    automation_engine.reload_settings()
    return jsonify({"success": True, "settings": get_all_settings()})

# ----------------- ACCOUNT CONNECTION API -----------------
@app.route("/api/account/status", methods=["GET"])
def account_status():
    settings = get_all_settings()
    direct_status = automation_engine.direct_service.get_status()
    meta_configured = bool(settings.get("meta_access_token") and settings.get("meta_page_id"))
    from services.browser_login import browser_login_service
    browser_status = browser_login_service.get_status()

    return jsonify({
        "engine_mode": settings.get("engine_mode", "direct_session"),
        "direct_session": direct_status,
        "browser_login": browser_status,
        "meta_api": {
            "configured": meta_configured,
            "page_id": settings.get("meta_page_id"),
            "verify_token": settings.get("meta_verify_token")
        }
    })

@app.route("/api/account/direct-login", methods=["POST"])
def direct_login():
    try:
        data = request.get_json(silent=True) or {}
        mode = data.get("login_type", "credentials") # 'credentials' or 'session_id'

        if mode == "session_id":
            session_id = data.get("session_id", "").strip()
            if not session_id:
                return jsonify({"error": "Session ID is required"}), 400
            ok, msg = automation_engine.direct_service.login_with_session_id(session_id)
        else:
            username = data.get("username", "").strip()
            password = data.get("password", "").strip()
            code = data.get("verification_code", "").strip() or None
            if not username or not password:
                return jsonify({"error": "Username and password are required"}), 400
            ok, msg = automation_engine.direct_service.login_with_credentials(username, password, verification_code=code)

        if ok:
            settings_to_update = {
                "ig_username": automation_engine.direct_service.username or username,
                "ig_session_valid": "1"
            }
            if mode == "credentials" and password:
                settings_to_update["ig_password"] = password
            update_settings(settings_to_update)
            # Start background comment monitor
            automation_engine.direct_service.start_comment_monitor(automation_engine)
            return jsonify({"success": True, "message": msg, "user": automation_engine.direct_service.username or username})
        elif msg and "2FA_REQUIRED" in str(msg):
            return jsonify({"error": "Two-Factor Authentication (2FA) is required. Please enter the 6-digit code sent to your phone or authenticator app.", "requires_2fa": True}), 200
        else:
            return jsonify({"error": str(msg) if msg else "Failed to connect to Instagram"}), 400
    except Exception as e:
        logger.error(f"Error in direct_login endpoint: {e}", exc_info=True)
        return jsonify({"error": f"Server login error: {str(e)}"}), 500

@app.route("/api/account/direct-logout", methods=["POST"])
def direct_logout():
    try:
        automation_engine.direct_service.logout()
        try:
            from services.browser_login import browser_login_service
            browser_login_service.cancel_login()
            browser_login_service.captured_username = None
            browser_login_service.status = "idle"
        except Exception:
            pass
        update_settings({
            "ig_session_valid": "0",
            "ig_username": "",
            "ig_password": ""
        })
        logger.info("Instagram account disconnected successfully.")
        return jsonify({"success": True, "message": "Instagram disconnected successfully"})
    except Exception as e:
        logger.error(f"Error during logout: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/account/browser-login/start", methods=["POST"])
def start_browser_login():
    from services.browser_login import browser_login_service
    ok, msg = browser_login_service.start_login(automation_engine.direct_service, automation_engine)
    if ok:
        return jsonify({"success": True, "message": msg})
    return jsonify({"error": msg}), 400

@app.route("/api/account/browser-login/status", methods=["GET"])
def browser_login_status():
    from services.browser_login import browser_login_service
    return jsonify(browser_login_service.get_status())

@app.route("/api/account/browser-login/cancel", methods=["POST"])
def cancel_browser_login():
    from services.browser_login import browser_login_service
    browser_login_service.cancel_login()
    return jsonify({"success": True})

@app.route("/api/account/meta-test", methods=["POST"])
def test_meta_api():
    data = request.get_json() or {}
    token = data.get("access_token") or get_setting("meta_access_token")
    if not token:
        return jsonify({"error": "No Meta Access Token provided"}), 400

    from services.meta_graph import MetaGraphService
    temp_service = MetaGraphService(access_token=token)
    ok, info = temp_service.test_connection()
    if ok:
        return jsonify({"success": True, "data": info})
    return jsonify({"error": info}), 400

# ----------------- TEST SIMULATOR API -----------------
@app.route("/api/simulate", methods=["POST"])
def simulate_comment():
    data = request.get_json() or {}
    username = data.get("username", "test_user").strip().replace("@", "")
    comment_text = data.get("comment_text", "").strip()
    is_follower = bool(data.get("is_follower", True))
    post_id = data.get("post_id", "reel_example_123")

    if not comment_text:
        return jsonify({"error": "Comment text is required for simulation"}), 400

    result = automation_engine.simulate_comment_event(
        username=username,
        comment_text=comment_text,
        is_follower_mock=is_follower,
        post_id=post_id
    )
    return jsonify(result)

@app.route("/api/logs/clear", methods=["POST"])
def api_clear_logs():
    clear_logs()
    return jsonify({"success": True})

# ----------------- ADMIN AUTHENTICATION API -----------------
@app.route("/api/auth/status", methods=["GET"])
def auth_status():
    return jsonify({
        "authenticated": bool(session.get("admin_logged_in")),
        "user": "admin" if session.get("admin_logged_in") else None
    })

@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    data = request.get_json() or {}
    username = data.get("username", "admin").strip()
    password = data.get("password", "").strip()
    configured_pwd = get_setting("admin_password", "admin")

    if password == configured_pwd:
        session["admin_logged_in"] = True
        session["admin_user"] = username or "admin"
        return jsonify({"success": True, "message": "Logged in successfully", "user": username or "admin"})
    return jsonify({"error": "Invalid admin password"}), 401

@app.route("/api/auth/logout", methods=["GET", "POST"])
def auth_logout():
    session.pop("admin_logged_in", None)
    session.pop("admin_user", None)
    if request.method == "GET":
        return redirect("/")
    return jsonify({"success": True, "message": "Logged out successfully"})

@app.route("/api/auth/change-password", methods=["POST"])
def auth_change_password():
    if not session.get("admin_logged_in"):
        return jsonify({"error": "Unauthorized. Please login first."}), 401

    data = request.get_json() or {}
    new_pwd = data.get("new_password", "").strip()
    if len(new_pwd) < 4:
        return jsonify({"error": "New password must be at least 4 characters long"}), 400

    update_settings({"admin_password": new_pwd})
    return jsonify({"success": True, "message": "Admin password updated successfully"})

# ----------------- QUICK UNIVERSAL MESSAGE API -----------------
@app.route("/api/message/universal", methods=["GET"])
def get_universal_message():
    camp = get_active_universal_campaign()
    if not camp:
        return jsonify({"error": "No universal campaign found"}), 404
    return jsonify({
        "id": camp["id"],
        "name": camp["name"],
        "dm_message": camp["dm_message"],
        "reply_to_comment": bool(camp["reply_to_comment"]),
        "comment_reply_text": camp.get("comment_reply_text", ""),
        "non_follower_reply": camp.get("non_follower_reply", ""),
        "follower_only": bool(camp.get("follower_only", 1))
    })

@app.route("/api/message/universal", methods=["POST"])
def save_universal_message():
    data = request.get_json() or {}
    dm_message = data.get("dm_message", "").strip()
    if not dm_message:
        return jsonify({"error": "DM message cannot be empty"}), 400

    updated = update_universal_dm_message(
        dm_message=dm_message,
        reply_to_comment=data.get("reply_to_comment"),
        comment_reply_text=data.get("comment_reply_text"),
        non_follower_reply=data.get("non_follower_reply"),
        follower_only=data.get("follower_only")
    )
    automation_engine.reload_settings()
    return jsonify({"success": True, "campaign": updated})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    logger.info(f"Starting InstaAutoDM server on http://0.0.0.0:{port} (debug={debug})")
    app.run(host="0.0.0.0", port=port, debug=debug)

