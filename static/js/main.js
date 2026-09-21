// InstaAutoDM Studio - Single-Page Private Engine Frontend Logic

document.addEventListener('DOMContentLoaded', () => {
  checkAuthStatus();
  initDirectLoginInputListeners();
  setupPeriodicRefresh();
});

// ----------------- 1. AUTHENTICATION & ACCESS CONTROL -----------------
async function checkAuthStatus() {
  try {
    const res = await fetch('/api/auth/status');
    const data = await res.json();
    const authGate = document.getElementById('authGateScreen');
    const studioApp = document.getElementById('studioAppView');

    if (data.authenticated) {
      if (authGate) authGate.style.display = 'none';
      if (studioApp) studioApp.style.display = 'flex';
      loadAccountStatus();
      loadUniversalSettings();
      loadActivityLogs();
    } else {
      if (authGate) authGate.style.display = 'flex';
      if (studioApp) studioApp.style.display = 'none';
    }
  } catch (err) {
    console.error("Error checking auth status:", err);
  }
}

async function handlePortalLogin(e) {
  e.preventDefault();
  const username = document.getElementById('portalUsername').value.trim();
  const password = document.getElementById('portalPassword').value.trim();
  const errBox = document.getElementById('portalLoginError');
  const btn = document.getElementById('btnPortalLogin');

  btn.disabled = true;
  btn.textContent = "Authenticating...";
  errBox.style.display = 'none';

  try {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    });
    const data = await res.json();
    btn.disabled = false;
    btn.textContent = "🔐 Sign In to Studio";

    if (res.ok) {
      showToast("Welcome! Signed into Private Studio.", "success");
      checkAuthStatus();
    } else {
      errBox.textContent = data.error || "Invalid username or password";
      errBox.style.display = 'block';
    }
  } catch (err) {
    btn.disabled = false;
    btn.textContent = "🔐 Sign In to Studio";
    errBox.textContent = "Network error connecting to authentication server";
    errBox.style.display = 'block';
  }
}

async function submitPortalLogout() {
  try {
    await fetch('/api/auth/logout', { method: 'POST' });
    showToast("Signed out successfully.", "info");
    checkAuthStatus();
  } catch (err) {
    console.error("Error logging out:", err);
  }
}

function openChangePasswordModal() {
  document.getElementById('newAdminPassword').value = "";
  document.getElementById('changePasswordModal').classList.add('open');
}

function closeChangePasswordModal() {
  document.getElementById('changePasswordModal').classList.remove('open');
}

async function submitChangePassword() {
  const new_password = document.getElementById('newAdminPassword').value.trim();
  if (new_password.length < 4) {
    showToast("Password must be at least 4 characters long", "warning");
    return;
  }

  try {
    const res = await fetch('/api/auth/change-password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_password })
    });
    const data = await res.json();
    if (res.ok) {
      showToast("Studio password updated successfully!", "success");
      closeChangePasswordModal();
    } else {
      showToast(data.error || "Failed to update password", "danger");
    }
  } catch (err) {
    showToast("Network error updating password", "danger");
  }
}

// ----------------- 2. INSTAGRAM ACCOUNT CONNECTION -----------------
function initDirectLoginInputListeners() {
  const usernameInput = document.getElementById('directUsername');
  const emailWarning = document.getElementById('directEmailWarning');
  const suggestedSpan = document.getElementById('suggestedHandle');
  if (!usernameInput) return;

  usernameInput.addEventListener('input', () => {
    const val = usernameInput.value.trim();
    if (val.includes('@')) {
      const handlePart = val.split('@')[0].replace(/^@+/, '');
      if (suggestedSpan) suggestedSpan.textContent = handlePart || 'your_username';
      if (emailWarning) emailWarning.style.display = 'block';
    } else {
      if (emailWarning) emailWarning.style.display = 'none';
    }
  });
}

function switchLoginMethod(method) {
  const tabs = {
    password: document.getElementById('tabMethodPassword'),
    session: document.getElementById('tabMethodSession')
  };
  const panes = {
    password: document.getElementById('paneMethodPassword'),
    session: document.getElementById('paneMethodSession')
  };

  Object.keys(tabs).forEach(k => {
    if (tabs[k]) {
      if (k === method) tabs[k].classList.add('active');
      else tabs[k].classList.remove('active');
    }
    if (panes[k]) {
      panes[k].style.display = (k === method) ? 'block' : 'none';
    }
  });
}

let dedicatedLoginPollInterval = null;

async function startDedicatedBrowserLogin() {
  const btnLaunch = document.getElementById('btnLaunchDedicated');
  const btnCancel = document.getElementById('btnCancelDedicated');
  const statusBox = document.getElementById('dedicatedLoginStatusBox');
  const statusMsg = document.getElementById('dedicatedLoginStatusMsg');
  const spinner = document.getElementById('dedicatedSpinner');

  if (btnLaunch) { btnLaunch.disabled = true; btnLaunch.textContent = "⏳ Launching Window..."; }
  if (btnCancel) btnCancel.style.display = 'inline-flex';
  if (statusBox) {
    statusBox.style.display = 'flex';
    statusBox.style.background = 'rgba(99, 102, 241, 0.12)';
    statusBox.style.borderColor = 'rgba(99, 102, 241, 0.4)';
  }
  if (statusMsg) {
    statusMsg.textContent = "Opening dedicated Instagram browser window... Please wait.";
    statusMsg.style.color = "var(--accent-cyan)";
  }
  if (spinner) spinner.style.display = 'inline-block';

  try {
    const res = await fetch('/api/account/browser-login/start', { method: 'POST' });
    const data = await res.json();

    if (!res.ok) {
      if (btnLaunch) { btnLaunch.disabled = false; btnLaunch.textContent = "🚀 Open Dedicated Login Window"; }
      if (btnCancel) btnCancel.style.display = 'none';
      if (statusMsg) {
        statusMsg.textContent = data.error || "Could not launch dedicated browser";
        statusMsg.style.color = "var(--accent-red)";
      }
      if (spinner) spinner.style.display = 'none';
      showToast(data.error || "Failed to start dedicated browser", "danger");
      return;
    }

    showToast("Instagram login window opening! Please log in there.", "info");

    // Start polling status
    if (dedicatedLoginPollInterval) clearInterval(dedicatedLoginPollInterval);
    dedicatedLoginPollInterval = setInterval(checkDedicatedLoginStatus, 2000);

  } catch (err) {
    if (btnLaunch) { btnLaunch.disabled = false; btnLaunch.textContent = "🚀 Open Dedicated Login Window"; }
    if (btnCancel) btnCancel.style.display = 'none';
    if (statusMsg) {
      statusMsg.textContent = "Network error starting browser login";
      statusMsg.style.color = "var(--accent-red)";
    }
    if (spinner) spinner.style.display = 'none';
    showToast("Network error starting dedicated browser", "danger");
  }
}

async function checkDedicatedLoginStatus() {
  const btnLaunch = document.getElementById('btnLaunchDedicated');
  const btnCancel = document.getElementById('btnCancelDedicated');
  const statusBox = document.getElementById('dedicatedLoginStatusBox');
  const statusMsg = document.getElementById('dedicatedLoginStatusMsg');
  const spinner = document.getElementById('dedicatedSpinner');

  try {
    const res = await fetch('/api/account/browser-login/status');
    const data = await res.json();

    if (data.status === 'in_progress') {
      if (statusMsg) {
        statusMsg.textContent = data.message || "Instagram login window is active. Please log in with your credentials...";
        statusMsg.style.color = "var(--accent-cyan)";
      }
    } else if (data.status === 'success') {
      clearInterval(dedicatedLoginPollInterval);
      dedicatedLoginPollInterval = null;

      if (statusBox) {
        statusBox.style.background = 'rgba(16, 185, 129, 0.15)';
        statusBox.style.borderColor = 'rgba(16, 185, 129, 0.4)';
      }
      if (statusMsg) {
        statusMsg.textContent = `✅ Connected successfully as @${data.username}! 24/7 background worker is active.`;
        statusMsg.style.color = "var(--accent-green)";
      }
      if (spinner) spinner.style.display = 'none';
      if (btnCancel) btnCancel.style.display = 'none';
      if (btnLaunch) { btnLaunch.disabled = false; btnLaunch.textContent = "🚀 Open Dedicated Login Window"; }

      showToast(`🎉 Connected successfully as @${data.username}!`, "success");
      setTimeout(() => {
        loadAccountStatus();
      }, 1200);

    } else if (data.status === 'cancelled') {
      clearInterval(dedicatedLoginPollInterval);
      dedicatedLoginPollInterval = null;

      if (statusMsg) {
        statusMsg.textContent = data.message || "Login cancelled or window closed.";
        statusMsg.style.color = "var(--accent-amber)";
      }
      if (spinner) spinner.style.display = 'none';
      if (btnCancel) btnCancel.style.display = 'none';
      if (btnLaunch) { btnLaunch.disabled = false; btnLaunch.textContent = "🚀 Open Dedicated Login Window"; }

    } else if (data.status === 'error') {
      clearInterval(dedicatedLoginPollInterval);
      dedicatedLoginPollInterval = null;

      if (statusBox) {
        statusBox.style.background = 'rgba(239, 68, 68, 0.12)';
        statusBox.style.borderColor = 'rgba(239, 68, 68, 0.35)';
      }
      if (statusMsg) {
        statusMsg.textContent = `❌ ${data.error || data.message || 'Login error'}`;
        statusMsg.style.color = "var(--accent-red)";
      }
      if (spinner) spinner.style.display = 'none';
      if (btnCancel) btnCancel.style.display = 'none';
      if (btnLaunch) { btnLaunch.disabled = false; btnLaunch.textContent = "🚀 Open Dedicated Login Window"; }
    }
  } catch (err) {
    console.error("Error checking browser login status:", err);
  }
}

async function cancelDedicatedBrowserLogin() {
  try {
    await fetch('/api/account/browser-login/cancel', { method: 'POST' });
    if (dedicatedLoginPollInterval) {
      clearInterval(dedicatedLoginPollInterval);
      dedicatedLoginPollInterval = null;
    }
    const btnLaunch = document.getElementById('btnLaunchDedicated');
    const btnCancel = document.getElementById('btnCancelDedicated');
    const statusMsg = document.getElementById('dedicatedLoginStatusMsg');
    const spinner = document.getElementById('dedicatedSpinner');

    if (btnLaunch) { btnLaunch.disabled = false; btnLaunch.textContent = "🚀 Open Dedicated Login Window"; }
    if (btnCancel) btnCancel.style.display = 'none';
    if (statusMsg) {
      statusMsg.textContent = "Login cancelled by user.";
      statusMsg.style.color = "var(--text-secondary)";
    }
    if (spinner) spinner.style.display = 'none';
    showToast("Browser login cancelled", "info");
  } catch (err) {
    console.error("Error cancelling login:", err);
  }
}

function togglePasswordVisibility(fieldId) {
  const input = document.getElementById(fieldId);
  if (!input) return;
  input.type = input.type === 'password' ? 'text' : 'password';
}

function toggleSessionIdBox() {
  const box = document.getElementById('sessionIdContentBox');
  const icon = document.getElementById('sessionIdToggleIcon');
  if (!box) return;
  const isHidden = box.style.display === 'none' || !box.style.display;
  box.style.display = isHidden ? 'block' : 'none';
  if (icon) icon.textContent = isHidden ? '▲ Hide Instructions' : '▼ Show Instructions';
}

async function loadAccountStatus() {
  try {
    const res = await fetch('/api/account/status');
    const data = await res.json();
    const directStatus = data.direct_session || {};
    const isDirectConnected = Boolean(directStatus.connected);

    const loggedInCard = document.getElementById('directLoggedInCard');
    const loginForm = document.getElementById('directLoginForm');
    const userTitle = document.getElementById('connectedUserTitle');
    const directBadge = document.getElementById('directStatusBadge');
    const headerBadge = document.getElementById('headerIgBadge');
    const lastCheckEl = document.getElementById('connectedLastCheck');

    if (isDirectConnected) {
      if (loggedInCard) loggedInCard.style.display = 'block';
      if (loginForm) loginForm.style.display = 'none';
      if (userTitle) userTitle.textContent = `@${directStatus.username || 'connected'}`;
      if (lastCheckEl) {
        lastCheckEl.textContent = directStatus.last_check ? `${directStatus.last_check}` : "Monitoring live";
      }
      if (directBadge) {
        directBadge.textContent = `24/7 Connected (@${directStatus.username || 'user'})`;
        directBadge.className = 'badge badge-success';
      }
      if (headerBadge) {
        headerBadge.textContent = `📸 @${directStatus.username || 'user'}`;
        headerBadge.className = 'badge badge-success';
      }
    } else {
      if (loggedInCard) loggedInCard.style.display = 'none';
      if (loginForm) loginForm.style.display = 'block';
      if (directBadge) {
        directBadge.textContent = 'Not Connected';
        directBadge.className = 'badge badge-warning';
      }
      if (headerBadge) {
        headerBadge.textContent = '📸 Instagram Disconnected';
        headerBadge.className = 'badge badge-warning';
      }
    }
  } catch (err) {
    console.error("Error loading account status:", err);
  }
}

async function submitDirectLogin() {
  const btn = document.getElementById('btnConnectDirect');
  const statusMsg = document.getElementById('directLoginStatusMsg');
  const usernameInput = document.getElementById('directUsername');
  let username = usernameInput ? usernameInput.value.trim() : "";
  const password = document.getElementById('directPassword').value;
  const twoFaInput = document.getElementById('direct2fa');
  const verification_code = twoFaInput ? twoFaInput.value.trim() : "";

  if (!username || !password) {
    showToast("Please enter your Instagram Handle and Password", "warning");
    return;
  }

  // Sanitize handle
  username = username.replace(/^@+/, '');

  if (username.includes('@')) {
    const suggested = username.split('@')[0];
    showToast(`Email detected! Use your Instagram handle (@${suggested}), not your email.`, "danger");
    if (statusMsg) {
      statusMsg.innerHTML = `⚠️ <strong>Email detected:</strong> Instagram login requires your username handle (e.g. <code>${suggested}</code>), not your email.`;
      statusMsg.style.color = "var(--accent-red)";
    }
    return;
  }

  btn.disabled = true;
  statusMsg.innerHTML = `<span>⏳ Connecting to Instagram... Please wait up to 20s</span>`;
  statusMsg.style.color = "var(--accent-cyan)";

  try {
    const res = await fetch('/api/account/direct-login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        login_type: 'credentials',
        username,
        password,
        verification_code
      })
    });

    let data;
    try {
      data = await res.json();
    } catch (parseErr) {
      btn.disabled = false;
      const errorMsg = res.status === 504 
        ? "Instagram timed out. Cloud servers (AWS) are blocked by Instagram's password firewall. Please click <strong>Option 2: Session ID Cookie</strong> above to connect instantly!"
        : `Server returned error (${res.status}). Please click <strong>Option 2: Session ID Cookie</strong> above to connect directly.`;
      statusMsg.innerHTML = `<span style="color: var(--accent-red); display: block; margin-top: 6px; line-height: 1.5;">${errorMsg}</span>`;
      showToast("Cloud connection blocked. Please use Option 2 (Session ID)", "warning");
      return;
    }

    btn.disabled = false;

    if (data.requires_2fa) {
      document.getElementById('direct2faGroup').style.display = 'block';
      statusMsg.textContent = "Enter the 2FA code sent to your phone or app";
      statusMsg.style.color = "var(--accent-amber)";
      showToast(data.error || "2FA code required", "warning");
      document.getElementById('direct2fa').focus();
      return;
    }

    if (res.ok) {
      showToast(`Connected successfully as @${data.user}!`, "success");
      statusMsg.textContent = "✅ Connected!";
      statusMsg.style.color = "var(--accent-green)";
      loadAccountStatus();
    } else {
      statusMsg.innerHTML = `<span style="color: var(--accent-red); display: block; margin-top: 6px; line-height: 1.5;">❌ ${data.error || "Connection failed"}</span>`;
      showToast(data.error || "Login failed", "danger");
    }
  } catch (err) {
    btn.disabled = false;
    statusMsg.innerHTML = `<span style="color: var(--accent-red); display: block; margin-top: 6px; line-height: 1.5;">⚠️ Cloud server IP blocked by Instagram. Please click <strong>Option 2: Session ID Cookie</strong> above to connect your account directly in 30 seconds!</span>`;
    showToast("Please use Option 2 (Session ID Cookie)", "warning");
  }
}

async function submitSessionIdLogin() {
  const session_id = document.getElementById('directSessionId').value.trim();
  const statusMsg = document.getElementById('sessionLoginStatusMsg');
  const btn = document.getElementById('btnConnectSession');

  if (!session_id) {
    showToast("Please paste your sessionid cookie value", "warning");
    return;
  }

  if (btn) { btn.disabled = true; btn.textContent = "Connecting..."; }
  if (statusMsg) { statusMsg.textContent = "Verifying session with Instagram..."; statusMsg.style.color = "var(--accent-cyan)"; }

  try {
    const res = await fetch('/api/account/direct-login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ login_type: 'session_id', session_id })
    });

    let data;
    try {
      data = await res.json();
    } catch (parseErr) {
      if (btn) { btn.disabled = false; btn.textContent = "⚡ Connect"; }
      if (statusMsg) { statusMsg.textContent = `Server error (${res.status})`; statusMsg.style.color = "var(--accent-red)"; }
      showToast(`Server returned ${res.status}`, "danger");
      return;
    }

    if (btn) { btn.disabled = false; btn.textContent = "⚡ Connect"; }

    if (res.ok) {
      if (statusMsg) { statusMsg.textContent = `✅ Connected as @${data.user}!`; statusMsg.style.color = "var(--accent-green)"; }
      showToast(`🎉 Connected successfully as @${data.user}!`, "success");
      loadAccountStatus();
    } else {
      if (statusMsg) { statusMsg.textContent = data.error || "Session connection failed"; statusMsg.style.color = "var(--accent-red)"; }
      showToast(data.error || "Session connection failed", "danger");
    }
  } catch (err) {
    if (btn) { btn.disabled = false; btn.textContent = "⚡ Connect"; }
    if (statusMsg) { statusMsg.textContent = "Network error connecting via session ID"; statusMsg.style.color = "var(--accent-red)"; }
    showToast("Network error connecting via session ID", "danger");
  }
}

function openDisconnectModal() {
  const modal = document.getElementById('disconnectConfirmModal');
  if (modal) {
    modal.classList.add('open');
  } else {
    if (confirm("Are you sure you want to disconnect your Instagram session?")) {
      executeDisconnect();
    }
  }
}

function closeDisconnectModal() {
  const modal = document.getElementById('disconnectConfirmModal');
  if (modal) modal.classList.remove('open');
}

async function executeDisconnect() {
  const confirmBtn = document.getElementById('btnConfirmDisconnect');
  const cardBtn = document.getElementById('btnDisconnectAccount');

  if (confirmBtn) {
    confirmBtn.disabled = true;
    confirmBtn.textContent = "Disconnecting...";
  }
  if (cardBtn) {
    cardBtn.disabled = true;
    cardBtn.textContent = "Disconnecting...";
  }

  try {
    const res = await fetch('/api/account/direct-logout', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' }
    });
    const data = await res.json();

    if (res.ok && data.success) {
      showToast("Instagram account disconnected successfully.", "info");
      closeDisconnectModal();

      // Immediately reflect disconnected state in UI
      const loggedInCard = document.getElementById('directLoggedInCard');
      const loginForm = document.getElementById('directLoginForm');
      const directBadge = document.getElementById('directStatusBadge');
      const headerBadge = document.getElementById('headerIgBadge');

      if (loggedInCard) loggedInCard.style.display = 'none';
      if (loginForm) loginForm.style.display = 'block';
      if (directBadge) {
        directBadge.textContent = 'Not Connected';
        directBadge.className = 'badge badge-warning';
      }
      if (headerBadge) {
        headerBadge.textContent = '📸 Instagram Disconnected';
        headerBadge.className = 'badge badge-warning';
      }

      await loadAccountStatus();
    } else {
      showToast(data.error || "Failed to disconnect Instagram", "danger");
    }
  } catch (err) {
    showToast("Network error disconnecting Instagram", "danger");
  } finally {
    if (confirmBtn) {
      confirmBtn.disabled = false;
      confirmBtn.textContent = "Yes, Disconnect";
    }
    if (cardBtn) {
      cardBtn.disabled = false;
      cardBtn.textContent = "Disconnect Account";
    }
  }
}

// Keep submitDirectLogout as an alias
function submitDirectLogout() {
  openDisconnectModal();
}

// ----------------- 3. AUTOMATION MESSAGES & RULES -----------------
async function loadUniversalSettings() {
  try {
    const res = await fetch('/api/message/universal');
    if (!res.ok) return;
    const data = await res.json();

    const followerGate = document.getElementById('ruleFollowerOnly');
    const replyToggle = document.getElementById('ruleReplyCommentToggle');
    const replyText = document.getElementById('ruleCommentReplyText');
    const dmMessage = document.getElementById('ruleDmMessage');

    if (followerGate) followerGate.checked = data.follower_only !== false;
    if (replyToggle) replyToggle.checked = data.reply_to_comment !== false;
    if (replyText) replyText.value = data.comment_reply_text || 'Check your DM @{username}! 📩✨';
    if (dmMessage) dmMessage.value = data.dm_message || '';
  } catch (err) {
    console.error("Error loading universal settings:", err);
  }
}

async function saveUniversalSettings() {
  const follower_only = document.getElementById('ruleFollowerOnly').checked;
  const reply_to_comment = document.getElementById('ruleReplyCommentToggle').checked;
  const comment_reply_text = document.getElementById('ruleCommentReplyText').value.trim();
  const dm_message = document.getElementById('ruleDmMessage').value.trim();
  const savedIndicator = document.getElementById('universalSavedIndicator');

  if (!dm_message) {
    showToast("Direct Message (DM) cannot be empty", "warning");
    return;
  }

  try {
    const res = await fetch('/api/message/universal', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        follower_only,
        reply_to_comment,
        comment_reply_text,
        dm_message
      })
    });
    const data = await res.json();

    if (res.ok) {
      showToast("Automation settings saved to PostgreSQL!", "success");
      if (savedIndicator) {
        savedIndicator.style.display = 'inline';
        setTimeout(() => { savedIndicator.style.display = 'none'; }, 3000);
      }
    } else {
      showToast(data.error || "Failed to save settings", "danger");
    }
  } catch (err) {
    showToast("Network error saving settings", "danger");
  }
}

// ----------------- 4. REAL-TIME ACTIVITY LOGS -----------------
async function loadActivityLogs() {
  try {
    const res = await fetch('/api/logs?limit=40');
    const data = await res.json();
    const tbody = document.getElementById('activityLogsTableBody');
    if (!tbody) return;

    if (!data.logs || data.logs.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="6" style="text-align: center; color: var(--text-muted); padding: 30px;">
            No comments logged yet. When followers comment on your videos, they will appear here live!
          </td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = data.logs.map(log => {
      const isFollowerBadge = log.is_follower
        ? '<span class="badge badge-success">✅ Follower</span>'
        : '<span class="badge badge-danger">❌ Non-Follower</span>';

      const replyBadge = log.comment_reply_status === 'sent'
        ? '<span class="badge badge-success">✅ Sent</span>'
        : (log.comment_reply_status === 'skipped' ? '<span class="badge badge-warning">⏸️ Skipped</span>' : '<span class="badge badge-secondary">-</span>');

      const dmBadge = log.dm_status === 'sent'
        ? '<span class="badge badge-success">✅ Delivered</span>'
        : (log.dm_status === 'gated_not_following' ? '<span class="badge badge-warning">🔒 Blocked (Not Following)</span>' : '<span class="badge badge-danger">❌ Error</span>');

      return `
        <tr>
          <td style="font-size: 0.78rem; color: var(--text-muted); white-space: nowrap;">${log.timestamp || '-'}</td>
          <td style="font-weight: 600; color: #fff;">@${log.commenter_username || 'anonymous'}</td>
          <td style="max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">"${log.comment_text || ''}"</td>
          <td>${isFollowerBadge}</td>
          <td>${replyBadge}</td>
          <td>${dmBadge}</td>
        </tr>
      `;
    }).join('');
  } catch (err) {
    console.error("Error loading activity logs:", err);
  }
}

async function clearActivityLogs() {
  if (!confirm("Clear all activity logs?")) return;
  try {
    await fetch('/api/logs/clear', { method: 'POST' });
    showToast("Activity logs cleared.", "info");
    loadActivityLogs();
  } catch (err) {
    showToast("Error clearing logs", "danger");
  }
}

// ----------------- 5. UTILITIES & TOAST -----------------
function showToast(message, type = 'info') {
  const container = document.getElementById('toastContainer');
  if (!container) return;

  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.innerHTML = `
    <div style="font-size: 0.88rem; font-weight: 500;">${message}</div>
  `;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.animation = 'fadeOut 0.3s ease forwards';
    setTimeout(() => { toast.remove(); }, 300);
  }, 4000);
}

function setupPeriodicRefresh() {
  setInterval(() => {
    const studioApp = document.getElementById('studioAppView');
    if (studioApp && studioApp.style.display !== 'none') {
      loadAccountStatus();
      loadActivityLogs();
    }
  }, 10000);
}
