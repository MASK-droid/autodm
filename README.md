# 🚀 AutoDM Studio - Instagram Auto DM & Follower Gate

A private, self-hosted web application for automating Instagram Comment-to-DM flows with **Follower Verification**.

When anyone comments on your Instagram posts, reels, or videos:
1. **Follower Verification**: The system checks if the commenter follows your Instagram account.
2. **DM Dispatch**: If they follow, your configured Direct Message is automatically sent to their DM inbox.
3. **Follower Gating**: If they do not follow, you can either silently skip them or automatically post a comment reply asking them to follow you first to unlock the DM!
4. **100% Free**: No subscription or Meta API fees required.

---

## 🌟 Key Features

- 💎 **Modern Dark-Mode Web Dashboard**: Glassmorphism UI with real-time stats, live log feed, and campaign manager.
- ✍️ **Quick DM Message Editor**: Dedicated live editor right on the dashboard. Type or change your DM message anytime and click "Save Message Now" to update it instantly!
- 🔐 **Admin Panel Security**: Protected with admin login and password authentication (default password: `admin`).
- 🐘 **PostgreSQL Native Support**: First-class support for PostgreSQL database (`psycopg2-binary` & `DATABASE_URL`).
- 👥 **Follower Gate**: Automatically verifies follower status before sending any DM.
- 🌐 **Universal Across All Videos & Reels**: Automatically triggers on any comment across all your videos and reels.
- ⚡ **Dual Engine Architecture**:
  - **Method 1: Direct Instagram Login (Zero Setup & Free)**: Log in with username/password or your browser `sessionid` cookie. No Meta developer account or Facebook Page required.
  - **Method 2: Meta Official Graph API (100% Free & Safe)**: Uses official Meta webhooks and Messenger Private Replies with zero account ban risk.
- 🧪 **Interactive Test Simulator**: Test your comment rules and follower gate right from your browser before going live.
- 🛡️ **Anti-Ban Safety**: Configurable humanized randomized delays (3-7s) and daily limits.

---

## 🛠️ Quick Start (Running Locally / On Your Server)

No Docker required! Built purely in Python + Flask.

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the Application
```bash
python app.py
```
Open your browser and navigate to:
```
http://localhost:5000
```
(or `http://YOUR_SERVER_IP:5000` when running on your server).

---

## 🖥️ Running 24/7 on Your Linux Server (Production)

### Method A: Quick Background Run (nohup)
```bash
nohup python app.py > server.log 2>&1 &
```

### Method B: As a Systemd Service (Recommended for Auto-Restart on Server Reboot)
1. Create a service file:
```bash
sudo nano /etc/systemd/system/autodm.service
```

2. Paste the following configuration (adjust path to your folder and user):
```ini
[Unit]
Description=AutoDM Studio Service
After=network.target

[Service]
User=root
WorkingDirectory=/path/to/instagram-auto-dm
ExecStart=/usr/bin/python3 app.py
Restart=always
RestartSec=5
Environment=PORT=5000

[Install]
WantedBy=multi-user.target
```

3. Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable autodm
sudo systemctl start autodm
```
Check status anytime with:
```bash
sudo systemctl status autodm
```

---

## 📱 How to Connect Your Instagram Account

Navigate to the **Instagram Account** tab in the web dashboard:

### Option 1: Direct Login via Session ID (Fastest & Zero Challenge)
1. In Chrome/Firefox/Edge on your PC, log into your Instagram account at [instagram.com](https://instagram.com).
2. Press `F12` to open Developer Tools.
3. Go to **Application** (or **Storage**) ➔ **Cookies** ➔ `https://www.instagram.com`.
4. Copy the value of the cookie named `sessionid`.
5. Paste it into the dashboard and click **Connect Instagram Account**.

### Option 2: Meta Official Graph API (100% Free)
1. Switch to **Meta Official Graph API** mode in the dashboard.
2. In your Meta Developer App, copy your **Page Access Token** and **Facebook Page ID / Instagram Business Account ID**.
3. Under **Webhooks** in the Meta Developer Portal, subscribe to `comments` for Instagram and set:
   - **Callback URL**: `https://YOUR_DOMAIN/api/webhook`
   - **Verify Token**: `instagram_auto_dm_secret_token`

---

## 🧪 Testing Your Rules

Go to the **Test Simulator** tab:
1. Enter a mock username (e.g. `john_doe`).
2. Type any comment (e.g. `Can I get the link?`).
3. Toggle **Simulate Follower Status** ON or OFF.
4. Click **Simulate Comment & Evaluate Pipeline** to see the follower check and message preview live!
