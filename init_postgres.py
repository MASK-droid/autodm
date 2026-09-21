import os
import sys
from dotenv import load_dotenv

load_dotenv()

def setup_postgresql():
    try:
        import psycopg2
        from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
    except ImportError:
        print("❌ Error: psycopg2 is not installed. Run: pip install psycopg2-binary")
        return False

    db_user = os.environ.get("POSTGRES_USER", "postgres")
    db_pass = os.environ.get("POSTGRES_PASSWORD", "12345678")
    db_host = os.environ.get("POSTGRES_HOST", "localhost")
    db_port = os.environ.get("POSTGRES_PORT", "5432")
    target_db = os.environ.get("POSTGRES_DB", "autodm_db")

    print(f"Connecting to PostgreSQL at {db_host}:{db_port} as user '{db_user}'...")

    # Step 1: Connect to maintenance db ('postgres') to check/create target database
    try:
        conn = psycopg2.connect(
            host=db_host,
            port=db_port,
            user=db_user,
            password=db_pass,
            dbname="postgres"
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()

        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
        exists = cursor.fetchone()
        if not exists:
            cursor.execute(f'CREATE DATABASE "{target_db}"')
            print(f"[OK] Successfully created PostgreSQL database: '{target_db}'")
        else:
            print(f"[INFO] PostgreSQL database '{target_db}' already exists.")

        cursor.close()
        conn.close()
    except Exception as e:
        print(f"[ERROR] Failed to connect to PostgreSQL maintenance database: {e}")
        return False

    # Step 2: Connect to target database and initialize schema
    try:
        conn = psycopg2.connect(
            host=db_host,
            port=db_port,
            user=db_user,
            password=db_pass,
            dbname=target_db
        )
        cursor = conn.cursor()

        print(f"[INFO] Creating tables and schemas in '{target_db}'...")

        # Settings
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key VARCHAR(100) PRIMARY KEY,
            value TEXT
        );
        """)

        # Campaigns
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaigns (
            id SERIAL PRIMARY KEY,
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
        );
        """)

        # Logs
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id SERIAL PRIMARY KEY,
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
        );
        """)

        # Admins
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            id SERIAL PRIMARY KEY,
            username VARCHAR(100) UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at VARCHAR(50)
        );
        """)

        # Processed comments tracking
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS processed_comments (
            comment_id VARCHAR(100) PRIMARY KEY,
            processed_at VARCHAR(50)
        );
        """)

        conn.commit()

        # Seed default settings if empty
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
            "admin_password": "admin"
        }
        for k, v in default_settings.items():
            cursor.execute("""
            INSERT INTO settings (key, value) VALUES (%s, %s)
            ON CONFLICT (key) DO NOTHING;
            """, (k, v))

        # Seed default Universal Campaign if empty
        cursor.execute("SELECT COUNT(*) FROM campaigns")
        count = cursor.fetchone()[0]
        if count == 0:
            from datetime import datetime
            default_dm = "Hey @{username}! 👋 Thanks for commenting on my video! Here is the special link you requested: https://example.com/exclusive-guide 🚀"
            default_non_follower = "Hey @{username}, please follow our account so we can send the link to your DM! ✨"
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute("""
            INSERT INTO campaigns (
                name, post_type, post_id_or_url, trigger_type, keywords,
                follower_only, dm_message, reply_to_comment, comment_reply_text,
                non_follower_action, non_follower_reply, active, created_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """, (
                "Universal Auto DM (All Videos & Reels - Followers Only)",
                "all",
                "",
                "any",
                "",
                1,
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

        print(f"[OK] PostgreSQL database '{target_db}' is fully initialized and ready!")
        return True

    except Exception as e:
        print(f"[ERROR] Error initializing PostgreSQL tables: {e}")
        return False

if __name__ == "__main__":
    success = setup_postgresql()
    sys.exit(0 if success else 1)
