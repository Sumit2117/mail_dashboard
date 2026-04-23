/* ============================================================
   Mail Dashboard — Frontend Logic
   ============================================================ */

document.addEventListener('DOMContentLoaded', () => {
    initDashboard();
});

let isConnected = false;

// ---- CSRF Token Helper ----
function getCsrfToken() {
    // Django stores CSRF token in a cookie named 'csrftoken'
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, 10) === 'csrftoken=') {
                cookieValue = cookie.substring(10);
                break;
            }
        }
    }
    return cookieValue;
}

function apiFetch(url, options = {}) {
    const headers = {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
    };
    const csrfToken = getCsrfToken();
    if (csrfToken) {
        headers['X-CSRFToken'] = csrfToken;
    }
    return fetch(url, {
        ...options,
        headers,
    });
}

// ---- Initialization ----
function initDashboard() {
    checkConnectionStatus();
    loadSentHistory();

    // Compose form submit
    const form = document.getElementById('compose-form');
    form.addEventListener('submit', handleSendEmail);

    // Connect form submit
    const connectForm = document.getElementById('connect-form');
    connectForm.addEventListener('submit', handleConnect);

    // Connect/Disconnect toggle button
    const toggleBtn = document.getElementById('connect-toggle-btn');
    toggleBtn.addEventListener('click', handleToggleConnection);

    // Refresh history button
    const refreshBtn = document.getElementById('refresh-history-btn');
    refreshBtn.addEventListener('click', () => {
        refreshBtn.classList.add('spinning');
        loadSentHistory().finally(() => {
            setTimeout(() => refreshBtn.classList.remove('spinning'), 400);
        });
    });

    // Auto-check connection every 60 seconds
    setInterval(checkConnectionStatus, 60000);
}

// ---- Connection Status ----
async function checkConnectionStatus() {
    const badge = document.getElementById('connection-badge');
    const textEl = document.getElementById('status-text');
    const emailEl = document.getElementById('status-email');
    const modal = document.getElementById('connect-modal');
    const toggleBtn = document.getElementById('connect-toggle-btn');

    try {
        const res = await fetch('/api/status/');
        const data = await res.json();

        badge.classList.remove('connected', 'disconnected');

        if (data.connected) {
            isConnected = true;
            badge.classList.add('connected');
            textEl.textContent = 'Connected';
            emailEl.textContent = data.email;
            modal.classList.add('hidden');
            toggleBtn.classList.add('is-connected');
            toggleBtn.title = 'Disconnect';
        } else {
            isConnected = false;
            badge.classList.add('disconnected');
            textEl.textContent = 'Not Connected';
            emailEl.textContent = 'Click connect to sign in';
            toggleBtn.classList.remove('is-connected');
            toggleBtn.title = 'Connect';
        }
    } catch (err) {
        isConnected = false;
        badge.classList.remove('connected');
        badge.classList.add('disconnected');
        textEl.textContent = 'Server Error';
        emailEl.textContent = 'Cannot reach backend';
    }
}

// ---- Connect ----
async function handleConnect(e) {
    e.preventDefault();

    const btn = document.getElementById('connect-btn');
    const errorEl = document.getElementById('connect-error');
    const email = document.getElementById('connect-email').value.trim();
    const password = document.getElementById('connect-password').value.trim();

    if (!email || !password) {
        showConnectError('Please fill in both fields');
        return;
    }

    // Set loading state
    btn.classList.add('sending');
    btn.disabled = true;
    errorEl.style.display = 'none';

    try {
        const res = await apiFetch('/api/connect/', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });

        const data = await res.json();

        if (data.success) {
            showToast(`Connected as ${data.email}!`, 'success');
            // Clear the form
            document.getElementById('connect-form').reset();
            // Update status
            checkConnectionStatus();
        } else {
            showConnectError(data.error || 'Connection failed');
        }
    } catch (err) {
        showConnectError('Network error — please try again');
    } finally {
        btn.classList.remove('sending');
        btn.disabled = false;
    }
}

function showConnectError(message) {
    const errorEl = document.getElementById('connect-error');
    errorEl.textContent = message;
    errorEl.style.display = 'block';
}

// ---- Toggle Connect / Disconnect ----
async function handleToggleConnection() {
    if (isConnected) {
        // Disconnect
        try {
            await apiFetch('/api/disconnect/', { method: 'POST' });
            showToast('Disconnected successfully', 'success');
            isConnected = false;
            checkConnectionStatus();
            // Show connect modal
            document.getElementById('connect-modal').classList.remove('hidden');
        } catch (err) {
            showToast('Failed to disconnect', 'error');
        }
    } else {
        // Show connect modal
        document.getElementById('connect-modal').classList.remove('hidden');
    }
}

// ---- Send Email ----
async function handleSendEmail(e) {
    e.preventDefault();

    if (!isConnected) {
        showToast('Please connect your email first', 'error');
        document.getElementById('connect-modal').classList.remove('hidden');
        return;
    }

    const btn = document.getElementById('send-btn');
    const recipient = document.getElementById('recipient-email').value.trim();
    const subject = document.getElementById('email-subject').value.trim();
    const body = document.getElementById('email-body').value.trim();

    // Validation
    if (!recipient || !subject || !body) {
        showToast('Please fill in all fields', 'error');
        return;
    }

    if (!isValidEmail(recipient)) {
        showToast('Please enter a valid email address', 'error');
        return;
    }

    // Set loading state
    btn.classList.add('sending');
    btn.disabled = true;

    try {
        const res = await apiFetch('/api/send/', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ recipient, subject, body })
        });

        const data = await res.json();

        if (data.success) {
            showToast(`Email sent to ${recipient}!`, 'success');
            document.getElementById('compose-form').reset();
            loadSentHistory();
        } else {
            showToast(data.error || 'Failed to send email', 'error');
            if (res.status === 401) {
                // Session expired, show connect modal
                isConnected = false;
                checkConnectionStatus();
                document.getElementById('connect-modal').classList.remove('hidden');
            }
        }
    } catch (err) {
        showToast('Network error — please try again', 'error');
    } finally {
        btn.classList.remove('sending');
        btn.disabled = false;
    }
}

// ---- Sent History ----
async function loadSentHistory() {
    const listEl = document.getElementById('history-list');

    try {
        const res = await fetch('/api/history/');
        const data = await res.json();

        if (!data.emails || data.emails.length === 0) {
            listEl.innerHTML = `
                <div class="empty-state" id="empty-state">
                    <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                        <rect x="2" y="4" width="20" height="16" rx="2"/>
                        <polyline points="22,4 12,13 2,4"/>
                    </svg>
                    <p>No emails sent yet</p>
                    <span>Compose your first email above</span>
                </div>
            `;
            return;
        }

        listEl.innerHTML = data.emails.map((email, index) => {
            const initials = getInitials(email.recipient);
            return `
                <div class="email-item" style="animation-delay: ${index * 0.05}s">
                    <div class="email-avatar">${initials}</div>
                    <div class="email-details">
                        <div class="email-recipient" title="${email.recipient}">${email.recipient}</div>
                        <div class="email-subject" title="${escapeHtml(email.subject)}">${escapeHtml(email.subject)}</div>
                        <div class="email-meta">
                            <span class="email-time">${email.sent_at}</span>
                            <span class="email-status ${email.status}">${email.status}</span>
                        </div>
                    </div>
                </div>
            `;
        }).join('');

    } catch (err) {
        listEl.innerHTML = `
            <div class="empty-state">
                <p>Failed to load history</p>
                <span>Please refresh the page</span>
            </div>
        `;
    }
}

// ---- Toast Notifications ----
function showToast(message, type = 'success') {
    const container = document.getElementById('toast-container');
    const icon = type === 'success' ? '✓' : '✕';

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `
        <span class="toast-icon">${icon}</span>
        <span>${escapeHtml(message)}</span>
    `;

    container.appendChild(toast);

    // Auto-remove after 4 seconds
    setTimeout(() => {
        toast.classList.add('removing');
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// ---- Utility Functions ----
function isValidEmail(email) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

function getInitials(email) {
    const name = email.split('@')[0];
    if (name.length >= 2) {
        return name.substring(0, 2).toUpperCase();
    }
    return name.charAt(0).toUpperCase();
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}
