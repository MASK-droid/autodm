import re
import logging
from database import (
    get_campaigns, add_log, get_all_settings, update_settings
)
from services.meta_graph import MetaGraphService
from services.direct_session import DirectSessionService

logger = logging.getLogger("AutomationEngine")

class AutomationEngine:
    def __init__(self):
        self.settings = get_all_settings()
        self.meta_service = MetaGraphService(
            access_token=self.settings.get("meta_access_token"),
            page_id=self.settings.get("meta_page_id"),
            verify_token=self.settings.get("meta_verify_token", "instagram_auto_dm_secret_token")
        )
        self.direct_service = DirectSessionService()

    def reload_settings(self):
        self.settings = get_all_settings()
        self.meta_service.access_token = self.settings.get("meta_access_token")
        self.meta_service.page_id = self.settings.get("meta_page_id")
        self.meta_service.verify_token = self.settings.get("meta_verify_token", "instagram_auto_dm_secret_token")

    def match_campaign(self, comment_text, post_id=None):
        """Finds the first active campaign that matches this comment and post."""
        campaigns = get_campaigns()
        normalized_comment = (comment_text or "").strip().lower()

        for camp in campaigns:
            if not camp.get("active"):
                continue

            # Post filter check
            post_type = camp.get("post_type", "all")
            camp_post_id = (camp.get("post_id_or_url") or "").strip()
            if post_type == "specific" and camp_post_id:
                if post_id and (camp_post_id not in str(post_id) and str(post_id) not in camp_post_id):
                    continue

            # Trigger check
            trigger_type = camp.get("trigger_type", "any")
            if trigger_type == "any":
                return camp

            if trigger_type == "keywords":
                raw_keywords = camp.get("keywords", "")
                keywords = [k.strip().lower() for k in raw_keywords.split(",") if k.strip()]
                # If any keyword is found in comment
                for kw in keywords:
                    if re.search(r'\b' + re.escape(kw) + r'\b', normalized_comment):
                        return camp

        return None

    def process_incoming_comment(self, commenter_username, commenter_id, comment_text, comment_id, post_id, engine_override=None):
        """
        Main pipeline when a comment is detected on an Instagram post.
        """
        self.reload_settings()
        engine_mode = engine_override or self.settings.get("engine_mode", "direct_session")

        # 1. Match campaign
        campaign = self.match_campaign(comment_text, post_id)
        if not campaign:
            logger.info(f"No active campaign matched comment: '{comment_text}' from @{commenter_username}")
            return {
                "matched": False,
                "reason": "No matching active campaign"
            }

        # 2. Check follower status
        follower_only = bool(campaign.get("follower_only", 1))
        is_follower = False
        check_err = None

        if follower_only:
            if engine_mode == "meta_api":
                is_follower, check_err = self.meta_service.check_is_follower(commenter_id)
            else:
                is_follower, check_err = self.direct_service.check_is_follower(commenter_username, commenter_id)

        # 3. Follower Gate Decision
        if follower_only and not is_follower:
            # Commenter is not following
            non_follower_action = campaign.get("non_follower_action", "skip")
            comment_reply_status = "skipped"

            if non_follower_action == "reply" and campaign.get("non_follower_reply"):
                reply_msg = campaign["non_follower_reply"].replace("{username}", commenter_username)
                if engine_mode == "meta_api" and comment_id:
                    ok, resp = self.meta_service.send_comment_reply(comment_id, reply_msg)
                    comment_reply_status = "sent" if ok else f"error: {resp}"
                else:
                    comment_reply_status = "reply_queued"

            add_log(
                engine=engine_mode,
                post_id=post_id,
                commenter_username=commenter_username,
                commenter_id=commenter_id,
                comment_text=comment_text,
                is_follower=False,
                dm_status="gated_not_following",
                dm_message="",
                comment_reply_status=comment_reply_status,
                error_message=f"Follower gate blocked DM. User does not follow. {check_err or ''}".strip()
            )

            return {
                "matched": True,
                "campaign": campaign["name"],
                "is_follower": False,
                "dm_sent": False,
                "status": "gated_not_following",
                "message": "User is not following the account. DM blocked per campaign rules."
            }

        # 4. User is following (or follower check is off) -> Send DM!
        dm_template = campaign.get("dm_message", "")
        dm_text = dm_template.replace("{username}", commenter_username)

        dm_sent = False
        dm_err = None

        if engine_mode == "meta_api":
            dm_sent, dm_err = self.meta_service.send_private_reply_dm(comment_id, dm_text)
        else:
            min_d = float(self.settings.get("min_delay_sec", 3))
            max_d = float(self.settings.get("max_delay_sec", 7))
            dm_sent, dm_err = self.direct_service.send_direct_message(
                commenter_username, dm_text, min_delay=min_d, max_delay=max_d
            )

        # 5. Optional Public Comment Reply
        comment_reply_status = "none"
        if campaign.get("reply_to_comment") and campaign.get("comment_reply_text"):
            pub_reply = campaign["comment_reply_text"].replace("{username}", commenter_username)
            if engine_mode == "meta_api" and comment_id:
                ok, resp = self.meta_service.send_comment_reply(comment_id, pub_reply)
                comment_reply_status = "sent" if ok else f"error: {resp}"
            else:
                ok, resp = self.direct_service.reply_to_comment(post_id, comment_id, pub_reply)
                comment_reply_status = "sent" if ok else f"error: {resp}"

        # 6. Save Log
        add_log(
            engine=engine_mode,
            post_id=post_id,
            commenter_username=commenter_username,
            commenter_id=commenter_id,
            comment_text=comment_text,
            is_follower=True if follower_only else None,
            dm_status="sent" if dm_sent else "error",
            dm_message=dm_text,
            comment_reply_status=comment_reply_status,
            error_message="" if dm_sent else str(dm_err)
        )

        return {
            "matched": True,
            "campaign": campaign["name"],
            "is_follower": True,
            "dm_sent": dm_sent,
            "status": "sent" if dm_sent else "error",
            "dm_text": dm_text,
            "error": None if dm_sent else str(dm_err)
        }

    def simulate_comment_event(self, username, comment_text, is_follower_mock=True, post_id="test_post_123"):
        """
        Interactive Simulator for testing campaigns and follower verification logic from the UI.
        """
        self.reload_settings()
        campaign = self.match_campaign(comment_text, post_id)

        if not campaign:
            return {
                "matched": False,
                "reason": "No active campaign matched your comment text or post filters."
            }

        follower_only = bool(campaign.get("follower_only", 1))
        steps = []
        steps.append(f"✅ Matched Campaign: **'{campaign['name']}'**")
        steps.append(f"🔍 Follower Gate Setting: {'Enabled (Must Follow)' if follower_only else 'Disabled (Send to anyone)'}")

        if follower_only and not is_follower_mock:
            steps.append(f"🚫 Follower Check Result: @{username} **does not follow** your account.")
            action = campaign.get("non_follower_action", "skip")
            if action == "reply" and campaign.get("non_follower_reply"):
                reply_text = campaign["non_follower_reply"].replace("{username}", username)
                steps.append(f"💬 Action: Send comment reply: \"{reply_text}\"")
            else:
                steps.append("🛑 Action: DM skipped silently.")

            # Record in logs for simulator
            add_log(
                engine="simulator",
                post_id=post_id,
                commenter_username=username,
                commenter_id="sim_12345",
                comment_text=comment_text,
                is_follower=False,
                dm_status="gated_not_following",
                dm_message="",
                comment_reply_status="simulated_reply" if action == "reply" else "skipped",
                error_message="Simulated non-follower check"
            )

            return {
                "matched": True,
                "campaign_name": campaign["name"],
                "follower_gate_passed": False,
                "dm_sent": False,
                "steps": steps,
                "preview_dm": None,
                "preview_comment_reply": campaign.get("non_follower_reply", "").replace("{username}", username) if action == "reply" else None
            }

        # Follower verified!
        if follower_only:
            steps.append(f"⭐ Follower Check Result: Verified! @{username} **is following** your account.")
        
        dm_text = campaign.get("dm_message", "").replace("{username}", username)
        steps.append(f"🚀 DM Triggered: Sending personalized message to @{username}'s inbox.")

        comment_reply = None
        if campaign.get("reply_to_comment") and campaign.get("comment_reply_text"):
            comment_reply = campaign["comment_reply_text"].replace("{username}", username)
            steps.append(f"💬 Public Reply to Comment: \"{comment_reply}\"")

        add_log(
            engine="simulator",
            post_id=post_id,
            commenter_username=username,
            commenter_id="sim_12345",
            comment_text=comment_text,
            is_follower=True,
            dm_status="sent",
            dm_message=dm_text,
            comment_reply_status="simulated_reply" if comment_reply else "none"
        )

        return {
            "matched": True,
            "campaign_name": campaign["name"],
            "follower_gate_passed": True,
            "dm_sent": True,
            "steps": steps,
            "preview_dm": dm_text,
            "preview_comment_reply": comment_reply
        }

automation_engine = AutomationEngine()
