import os
import sys
import logging
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("Database")

# Determine DB Mode: PostgreSQL or SQLite
DATABASE_URL = os.environ.get("DATABASE_URL")
POSTGRES_HOST = os.environ.get("POSTGRES_HOST")
POSTGRES_DB = os.environ.get("POSTGRES_DB")
POSTGRES_USER = os.environ.get("POSTGRES_USER")
POSTGRES_PASSWORD = os.environ.get("POSTGRES_PASSWORD")
POSTGRES_PORT = os.environ.get("POSTGRES_PORT", "5432")

USE_POSTGRES = bool(DATABASE_URL or (POSTGRES_HOST and POSTGRES_DB))
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "autodm.db")

pg_available = False
if USE_POSTGRES:
    try:
        import psycopg2
        from psycopg2.extras import RealDictCursor
        pg_available = True
    except ImportError:
        logger.warning("psycopg2 not found, falling back to SQLite.")
        pg_available = False

def get_connection():
    """Returns database connection based on configured engine (Postgres or SQLite)."""
    global USE_POSTGRES
    if USE_POSTGRES and pg_available:
        try:
            if DATABASE_URL:
                conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
            else:
                conn = psycopg2.connect(
                    host=POSTGRES_HOST,
                    port=POSTGRES_PORT,
                    dbname=POSTGRES_DB,
                    user=POSTGRES_USER,
                    password=POSTGRES_PASSWORD,
                    cursor_factory=RealDictCursor
                )
            return conn, "postgres"
        except Exception as e:
            err_msg = str(e)
            target_db = POSTGRES_DB or "autodm_db"
            if "does not exist" in err_msg.lower() and target_db and target_db != "postgres":
                try:
                    from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
                    m_conn = psycopg2.connect(
                        host=POSTGRES_HOST or "localhost",
                        port=POSTGRES_PORT or "5432",
                        dbname="postgres",
                        user=POSTGRES_USER or "postgres",
                        password=POSTGRES_PASSWORD or "12345678"
                    )
                    m_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
                    m_cur = m_conn.cursor()
                    m_cur.execute(f'CREATE DATABASE "{target_db}"')
                    m_cur.close()
                    m_conn.close()
                    logger.info(f"Auto-created missing PostgreSQL database '{target_db}'. Retrying connection...")
                    
                    if DATABASE_URL:
                        conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
                    else:
                        conn = psycopg2.connect(
                            host=POSTGRES_HOST,
                            port=POSTGRES_PORT,
                            dbname=target_db,
                            user=POSTGRES_USER,
                            password=POSTGRES_PASSWORD,
                            cursor_factory=RealDictCursor
                        )
                    return conn, "postgres"
                except Exception as e2:
                    logger.warning(f"Could not auto-create PostgreSQL database ({e2}). Falling back to SQLite.")
            else:
                logger.warning(f"PostgreSQL connection failed ({e}). Falling back to local SQLite.")
    
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn, "sqlite"

def execute_query(sql, params=None, fetch=None, commit=False):
    """
    Executes a query supporting both Postgres (%s) and SQLite (?) placeholders.
    """
    conn, engine = get_connection()
    cursor = conn.cursor()

    if params is None:
        params = ()

    # Adapt placeholder
    adapted_sql = sql
    if engine == "sqlite":
        adapted_sql = sql.replace("%s", "?")
    elif engine == "postgres":
        adapted_sql = sql.replace("?", "%s")

    try:
        cursor.execute(adapted_sql, params)
        result = None
        if fetch == "one":
            row = cursor.fetchone()
            result = dict(row) if row else None
        elif fetch == "all":
            rows = cursor.fetchall()
            result = [dict(r) for r in rows]
        elif fetch == "lastrowid":
            if engine == "sqlite":
                result = cursor.lastrowid
            else:
                # In postgres, caller should use RETURNING id or check
                result = cursor.fetchone()["id"] if cursor.description else None

        if commit:
            conn.commit()

        return result
    finally:
        cursor.close()
        conn.close()

def init_db():
    conn, engine = get_connection()
    cursor = conn.cursor()

    id_type = "SERIAL PRIMARY KEY" if engine == "postgres" else "INTEGER PRIMARY KEY AUTOINCREMENT"

    # Settings table
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS settings (
        key VARCHAR(100) PRIMARY KEY,
        value TEXT
    )
    """)

    # Campaigns table
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS campaigns (
        id {id_type},
        name VARCHAR(255) NOT NULL,
        post_type VARCHAR(50) DEFAULT 'all',
        post_id_or_url TEXT,
        trigger_type VARCHAR(50) DEFAULT 'any',
        keywords TEXT DEFAULT '',
        follower_only INT DEFAULT 1,
        dm_message TEXT NOT NULL,
        reply_to_comment INT DEFAULT 0,
        comment_reply_text TEXT,
        non_follower_action VARCHAR(50) DEFAULT 'skip',
        non_follower_reply TEXT,
        active INT DEFAULT 1,
        created_at VARCHAR(50)
    )
    """)

    # Logs table
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS logs (
        id {id_type},
        timestamp VARCHAR(50),
        engine VARCHAR(50),
        post_id TEXT,
        commenter_username VARCHAR(100),
        commenter_id VARCHAR(100),
        comment_text TEXT,
        is_follower INT,
        dm_status VARCHAR(50),
        dm_message TEXT,
        comment_reply_status VARCHAR(50),
        error_message TEXT
    )
    """)

    # Admin users table
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS admins (
        id {id_type},
        username VARCHAR(100) UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at VARCHAR(50)
    )
    """)

    # Processed comments tracking table
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS processed_comments (
        comment_id VARCHAR(100) PRIMARY KEY,
        processed_at VARCHAR(50)
    )
    """)

    conn.commit()

    # Default settings
    default_settings = {
        "engine_mode": "direct_session",
        "ig_username": "",
        "ig_session_valid": "0",
        "meta_page_id": "",
        "meta_access_token": "",
        "meta_verify_token": "instagram_auto_dm_secret_token",
        "min_delay_sec": "3",
        "max_delay_sec": "7",
        "daily_dm_limit": "80",
        "admin_password": "admin" # Default admin password
    }

    placeholder = "%s" if engine == "postgres" else "?"
    for k, v in default_settings.items():
        if engine == "postgres":
            cursor.execute("""
            INSERT INTO settings (key, value) VALUES (%s, %s)
            ON CONFLICT (key) DO NOTHING
            """, (k, v))
        else:
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    # Check campaigns count
    cursor.execute("SELECT COUNT(*) FROM campaigns")
    count_row = cursor.fetchone()
    count = count_row[0] if (count_row and not hasattr(count_row, "values")) else (list(count_row.values())[0] if count_row else 0)

    if count == 0:
        default_dm = "Hey @{username}! 👋 Thanks for commenting on my video! Here is the special link you requested: https://example.com/exclusive-guide 🚀"
        default_non_follower = "Hey @{username}, please follow our account so we can send the link to your DM! ✨"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute(f"""
        INSERT INTO campaigns (
            name, post_type, post_id_or_url, trigger_type, keywords,
            follower_only, dm_message, reply_to_comment, comment_reply_text,
            non_follower_action, non_follower_reply, active, created_at
        ) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})
        """, (
            "Universal Auto DM (All Videos & Reels - Followers Only)",
            "all",
            "",
            "any",
            "",
            1, # Strictly followers only!
            default_dm,
            1,
            "Sent you a DM! Check your inbox 📩",
            "reply",
            default_non_follower,
            1,
            now_str
        ))

    conn.commit()
    cursor.close()
    conn.close()

# ----------------- Settings Helpers -----------------
def get_all_settings():
    rows = execute_query("SELECT key, value FROM settings", fetch="all") or []
    return {r["key"]: r["value"] for r in rows}

def get_setting(key, default=None):
    row = execute_query("SELECT value FROM settings WHERE key = ?", (key,), fetch="one")
    return row["value"] if row else default

def update_settings(settings_dict):
    conn, engine = get_connection()
    cursor = conn.cursor()
    for k, v in settings_dict.items():
        if engine == "postgres":
            cursor.execute("""
            INSERT INTO settings (key, value) VALUES (%s, %s)
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
            """, (k, str(v)))
        else:
            cursor.execute("""
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """, (k, str(v)))
    conn.commit()
    cursor.close()
    conn.close()

# ----------------- Campaign Helpers -----------------
def get_campaigns():
    return execute_query("SELECT * FROM campaigns ORDER BY id DESC", fetch="all") or []

def get_campaign(campaign_id):
    return execute_query("SELECT * FROM campaigns WHERE id = ?", (campaign_id,), fetch="one")

def get_active_universal_campaign():
    """Gets the active campaign for all posts (Universal)."""
    camp = execute_query("SELECT * FROM campaigns WHERE active = 1 AND post_type = 'all' ORDER BY id ASC", fetch="one")
    if not camp:
        camps = get_campaigns()
        return camps[0] if camps else None
    return camp

def update_universal_dm_message(dm_message, reply_to_comment=None, comment_reply_text=None, non_follower_reply=None, follower_only=None):
    """
    Direct Quick-Update for the Universal Auto DM Message from the Admin Panel.
    """
    camp = get_active_universal_campaign()
    if not camp:
        return None

    camp_id = camp["id"]
    conn, engine = get_connection()
    cursor = conn.cursor()

    fields = ["dm_message = ?"]
    params = [dm_message]

    if reply_to_comment is not None:
        fields.append("reply_to_comment = ?")
        params.append(1 if reply_to_comment else 0)

    if comment_reply_text is not None:
        fields.append("comment_reply_text = ?")
        params.append(comment_reply_text)

    if non_follower_reply is not None:
        fields.append("non_follower_reply = ?")
        params.append(non_follower_reply)

    if follower_only is not None:
        fields.append("follower_only = ?")
        params.append(1 if follower_only else 0)

    params.append(camp_id)
    sql = f"UPDATE campaigns SET {', '.join(fields)} WHERE id = ?"
    if engine == "postgres":
        sql = sql.replace("?", "%s")

    cursor.execute(sql, tuple(params))
    conn.commit()
    cursor.close()
    conn.close()
    return get_campaign(camp_id)

def create_campaign(data):
    conn, engine = get_connection()
    cursor = conn.cursor()
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    placeholder = "%s" if engine == "postgres" else "?"

    sql = f"""
    INSERT INTO campaigns (
        name, post_type, post_id_or_url, trigger_type, keywords,
        follower_only, dm_message, reply_to_comment, comment_reply_text,
        non_follower_action, non_follower_reply, active, created_at
    ) VALUES ({','.join([placeholder]*13)})
    """
    if engine == "postgres":
        sql += " RETURNING id"

    params = (
        data.get("name", "Untitled Campaign"),
        data.get("post_type", "all"),
        data.get("post_id_or_url", ""),
        data.get("trigger_type", "any"),
        data.get("keywords", ""),
        1 if data.get("follower_only", True) else 0,
        data.get("dm_message", ""),
        1 if data.get("reply_to_comment", False) else 0,
        data.get("comment_reply_text", ""),
        data.get("non_follower_action", "skip"),
        data.get("non_follower_reply", ""),
        1 if data.get("active", True) else 0,
        created_at
    )

    cursor.execute(sql, params)
    campaign_id = cursor.fetchone()["id"] if engine == "postgres" else cursor.lastrowid
    conn.commit()
    cursor.close()
    conn.close()
    return get_campaign(campaign_id)

def update_campaign(campaign_id, data):
    sql = """
    UPDATE campaigns SET
        name = ?, post_type = ?, post_id_or_url = ?, trigger_type = ?,
        keywords = ?, follower_only = ?, dm_message = ?, reply_to_comment = ?,
        comment_reply_text = ?, non_follower_action = ?, non_follower_reply = ?,
        active = ?
    WHERE id = ?
    """
    params = (
        data.get("name"),
        data.get("post_type", "all"),
        data.get("post_id_or_url", ""),
        data.get("trigger_type", "any"),
        data.get("keywords", ""),
        1 if data.get("follower_only", True) else 0,
        data.get("dm_message", ""),
        1 if data.get("reply_to_comment", False) else 0,
        data.get("comment_reply_text", ""),
        data.get("non_follower_action", "skip"),
        data.get("non_follower_reply", ""),
        1 if data.get("active", True) else 0,
        campaign_id
    )
    execute_query(sql, params, commit=True)
    return get_campaign(campaign_id)

def toggle_campaign(campaign_id):
    execute_query("UPDATE campaigns SET active = CASE WHEN active = 1 THEN 0 ELSE 1 END WHERE id = ?", (campaign_id,), commit=True)
    return get_campaign(campaign_id)

def delete_campaign(campaign_id):
    execute_query("DELETE FROM campaigns WHERE id = ?", (campaign_id,), commit=True)
    return True

# ----------------- Logs Helpers -----------------
def add_log(engine, post_id, commenter_username, commenter_id, comment_text, is_follower, dm_status, dm_message="", comment_reply_status="", error_message=""):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sql = """
    INSERT INTO logs (
        timestamp, engine, post_id, commenter_username, commenter_id,
        comment_text, is_follower, dm_status, dm_message,
        comment_reply_status, error_message
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    params = (
        timestamp, engine, str(post_id or ""), str(commenter_username or ""),
        str(commenter_id or ""), str(comment_text or ""),
        1 if is_follower else 0, dm_status, dm_message,
        comment_reply_status, error_message
    )
    execute_query(sql, params, commit=True)

def get_logs(limit=100):
    return execute_query("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,), fetch="all") or []

def clear_logs():
    execute_query("DELETE FROM logs", commit=True)

# ----------------- Comment Deduplication Helpers -----------------
def is_comment_processed(comment_id):
    row = execute_query("SELECT 1 FROM processed_comments WHERE comment_id = ?", (str(comment_id),), fetch="one")
    return bool(row)

def mark_comment_processed(comment_id):
    conn, engine = get_connection()
    cursor = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if engine == "postgres":
        cursor.execute("""
        INSERT INTO processed_comments (comment_id, processed_at) VALUES (%s, %s)
        ON CONFLICT (comment_id) DO NOTHING
        """, (str(comment_id), now_str))
    else:
        cursor.execute("""
        INSERT OR IGNORE INTO processed_comments (comment_id, processed_at) VALUES (?, ?)
        """, (str(comment_id), now_str))
    conn.commit()
    cursor.close()
    conn.close()

# ----------------- Analytics Stats -----------------
def get_stats():
    conn, engine = get_connection()
    cursor = conn.cursor()

    def get_cnt(query):
        cursor.execute(query)
        row = cursor.fetchone()
        if not row:
            return 0
        if hasattr(row, "values"):
            return list(row.values())[0]
        return row[0]

    total_comments = get_cnt("SELECT COUNT(*) FROM logs")
    total_dms = get_cnt("SELECT COUNT(*) FROM logs WHERE dm_status = 'sent'")
    total_gated = get_cnt("SELECT COUNT(*) FROM logs WHERE dm_status = 'gated_not_following'")
    total_followers = get_cnt("SELECT COUNT(*) FROM logs WHERE is_follower = 1")
    active_campaigns = get_cnt("SELECT COUNT(*) FROM campaigns WHERE active = 1")

    cursor.close()
    conn.close()

    return {
        "total_comments": total_comments,
        "total_dms_sent": total_dms,
        "total_gated_non_followers": total_gated,
        "total_followers_verified": total_followers,
        "active_campaigns": active_campaigns,
        "database_engine": engine
    }

# Auto-initialize on module load
init_db()
