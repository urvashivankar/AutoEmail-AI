const API_URL = window.AUTOEMAIL_API_URL || 'http://localhost:8002/api';

let currentPage = 1;
const limit = 20;
let intentChartInstance = null;

function normalizeStatus(status) {
    return String(status || 'unprocessed').toLowerCase();
}

function displayStatus(status) {
    const labels = {
        pending: 'Pending',
        approved: 'Approved',
        replied: 'Replied',
        sent: 'Replied',
        rejected: 'Rejected',
        send_failed: 'Send Failed',
        failed: 'Send Failed',
        unprocessed: 'Unprocessed'
    };
    return labels[normalizeStatus(status)] || status || 'Unprocessed';
}

function statusBadgeClass(status) {
    const normalized = normalizeStatus(status);
    if (normalized === 'sent') return 'replied';
    if (normalized === 'failed') return 'send-failed';
    return normalized.replace(/_/g, '-');
}

function isPending(email) {
    return normalizeStatus(email.status) === 'pending';
}

function isSendFailed(email) {
    return ['send_failed', 'failed'].includes(normalizeStatus(email.status));
}

function reconcileEmailStatus(email) {
    if (!email) return email;
    const normalized = normalizeStatus(email.status);
    const delivery = normalizeStatus(email.delivery_status);
    if (normalized === 'approved' && !['sent', 'verified'].includes(delivery)) {
        return { ...email, status: 'send_failed' };
    }
    if (normalized === 'approved' && ['sent', 'verified'].includes(delivery)) {
        return { ...email, status: 'replied' };
    }
    return email;
}

function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    }[char]));
}

// Toast Notification System
function showToast(message, type = 'success') {
    let container = document.getElementById('toast-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'toast-container';
        document.body.appendChild(container);
    }
    
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    
    container.appendChild(toast);
    
    // Remove after animation (3s total)
    setTimeout(() => {
        if (toast.parentNode === container) {
            container.removeChild(toast);
        }
    }, 3000);
}

// Fetch Dashboard Stats
async function fetchActivity() {
    try {
        const res = await fetch(`${API_URL}/activity`);
        const logs = await res.json();
        const feed = document.getElementById('activity-feed');
        feed.innerHTML = '';
        if (logs.length === 0) {
            feed.innerHTML = '<p class="activity-empty">No recent activity.</p>';
            return;
        }
        logs.forEach(log => {
            const item = document.createElement('div');
            item.className = 'activity-item';
            const time = new Date(log.timestamp).toLocaleTimeString();
            item.innerHTML = `<span class="activity-time">${time}</span> <strong>${log.agent}</strong>: ${log.action}`;
            feed.appendChild(item);
        });
        // Update activity count badge
        const countBadge = document.getElementById('activity-count');
        if (countBadge) countBadge.textContent = logs.length;
    } catch (e) {
        console.error('Error fetching activity:', e);
    }
}

async function fetchHealth() {
    try {
        const res = await fetch(`${API_URL}/health`);
        const health = await res.json();
        const container = document.getElementById('agent-health');
        container.innerHTML = '';
        Object.entries(health).forEach(([agent, status]) => {
            const statusColor = status === 'online' ? 'var(--success)' : 'var(--danger)';
            const item = document.createElement('div');
            item.className = 'health-item';
            item.innerHTML = `<span class="agent-name">${agent}</span> <span class="status-badge" style="color:${statusColor}">${status}</span>`;
            container.appendChild(item);
        });
    } catch (e) {
        console.error('Error fetching health:', e);
    }
}

async function fetchGmailStatus() {
    try {
        const res = await fetch(`${API_URL}/gmail_status`);
        const data = await res.json();
        
        const nameEl = document.getElementById('gmail-name');
        const statusEl = document.getElementById('gmail-status');
        const dotEl = document.getElementById('connection-dot');
        
        if (!nameEl) return;
        
        if (data.connected) {
            nameEl.textContent = 'Connected';
            statusEl.textContent = data.address;
            dotEl.style.background = 'var(--success)';
        } else {
            nameEl.textContent = 'Disconnected';
            statusEl.textContent = 'Missing Credentials';
            dotEl.style.background = 'var(--danger)';
        }
    } catch (e) {
        console.error('Error fetching gmail status:', e);
        const nameEl = document.getElementById('gmail-name');
        if (nameEl) {
            nameEl.textContent = 'Error';
            document.getElementById('gmail-status').textContent = 'Backend Offline';
            document.getElementById('connection-dot').style.background = 'var(--danger)';
        }
    }
}

async function fetchStats() {
    try {
        const res = await fetch(`${API_URL}/stats`);
        const data = await res.json();
        
        // Update basic cards
        if (document.getElementById('stat-total')) document.getElementById('stat-total').textContent = data.total_processed ?? data.total;
        if (document.getElementById('stat-pending')) document.getElementById('stat-pending').textContent = data.pending;
        if (document.getElementById('stat-replied')) document.getElementById('stat-replied').textContent = data.auto_replied;
        if (document.getElementById('stat-high')) document.getElementById('stat-high').textContent = data.high_priority;
        
        // Update sentiment cards
        if (document.getElementById('stat-positive')) document.getElementById('stat-positive').textContent = data.sentiments.Positive;
        if (document.getElementById('stat-neutral')) document.getElementById('stat-neutral').textContent = data.sentiments.Neutral;
        if (document.getElementById('stat-negative')) document.getElementById('stat-negative').textContent = data.sentiments.Negative;

        // Render Chart.js if canvas exists
        const ctx = document.getElementById('intentChart');
        if (ctx && window.Chart) {
            const labels = Object.keys(data.intent_breakdown);
            const values = Object.values(data.intent_breakdown);
            
            if (intentChartInstance) {
                intentChartInstance.data.labels = labels;
                intentChartInstance.data.datasets[0].data = values;
                intentChartInstance.update();
            } else {
                intentChartInstance = new Chart(ctx, {
                    type: 'doughnut',
                    data: {
                        labels: labels,
                        datasets: [{
                            label: 'Email Categories',
                            data: values,
                            backgroundColor: [
                                '#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#64748b'
                            ],
                            borderWidth: 0
                        }]
                    },
                    options: {
                        responsive: true,
                        plugins: {
                            legend: {
                                position: 'right',
                                labels: { color: '#b3b3b3' }
                            },
                            title: {
                                display: true,
                                text: 'Email Categories Breakdown',
                                color: '#ffffff'
                            }
                        }
                    }
                });
            }
        }
    } catch (error) {
        console.error("Error fetching stats:", error);
    }
}

function refreshLiveViews() {
    if (document.getElementById('stat-total')) fetchStats();
    if (document.getElementById('activity-feed')) fetchActivity();
    if (document.getElementById('agent-health')) fetchHealth();
    if (document.getElementById('gmail-name')) fetchGmailStatus();
    if (document.getElementById('inbox-summary')) {
        fetchEmails();
    }
    if (document.getElementById('queue-list')) {
        fetchQueue();
    }
}


function updateInboxSummary(total, unread, high, pending, replied) {
    const summaryDiv = document.getElementById('inbox-summary');
    if (!summaryDiv) return;
    
    summaryDiv.innerHTML = `
        <div class="summary-stat"><div class="label">Total Synced</div><div class="val">${total}</div></div>
        <div class="summary-stat"><div class="label">Unread</div><div class="val">${unread}</div></div>
        <div class="summary-stat"><div class="label">High Priority</div><div class="val">${high}</div></div>
        <div class="summary-stat"><div class="label">Pending Approval</div><div class="val">${pending}</div></div>
        <div class="summary-stat"><div class="label">Auto Replied</div><div class="val">${replied}</div></div>
    `;
}

function renderEmptyState() {
    return `
        <div class="empty-state">
            <svg class="empty-icon" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <path d="M4 7.00005L10.2 11.65C11.2667 12.45 12.7333 12.45 13.8 11.65L20 7" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                <rect x="3" y="5" width="18" height="14" rx="2" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            </svg>
            <h2>Your Inbox is Empty</h2>
            <p style="color: var(--text-secondary); margin-bottom: 1.5rem;">No emails have been processed yet.</p>
            <button class="btn" onclick="window.location.href='workflow.html'">Go to Workflow to Process New Emails</button>
        </div>
    `;
}

function changePage(direction) {
    currentPage += direction;
    fetchEmails();
}

async function fetchEmails() {
    const listDiv = document.getElementById('email-list');
    if (!listDiv) return;
    
    // Show Skeletons
    listDiv.innerHTML = `
        <div class="skeleton skeleton-card"></div>
        <div class="skeleton skeleton-card"></div>
        <div class="skeleton skeleton-card"></div>
    `;
    
    try {
        // Fetch stats first for the top bar
        const statsRes = await fetch(`${API_URL}/stats`);
        const stats = await statsRes.json();
        updateInboxSummary(stats.total, stats.unread, stats.high_priority, stats.pending, stats.auto_replied);
        
        // Fetch paginated emails
        const res = await fetch(`${API_URL}/emails?page=${currentPage}&limit=${limit}`);
        const data = await res.json();
        const emails = data.emails;
        
        listDiv.innerHTML = '';
        
        if (emails.length === 0) {
            listDiv.innerHTML = renderEmptyState();
            document.getElementById('pagination-controls').classList.add('hidden');
            return;
        }
        
        emails.forEach(rawEmail => {
            const email = reconcileEmailStatus(rawEmail);
            const item = document.createElement('a');
            item.href = `email-details.html?id=${email.id}`;
            item.className = 'email-item';
            item.style.alignItems = 'flex-start';
            
            let priorityBadgeClass = email.priority ? email.priority.toLowerCase() : 'unprocessed';
            
            let actionButtons = '';
            if (isPending(email)) {
                actionButtons = `
                    <div style="margin-top:12px; display:flex; gap:8px;">
                        <button class="btn btn-success btn-sm" onclick="event.preventDefault(); quickAction(${email.id}, 'Approve')">Approve & Send</button>
                        <button class="btn btn-danger btn-sm" onclick="event.preventDefault(); quickAction(${email.id}, 'Reject')">Reject</button>
                    </div>
                `;
            } else if (isSendFailed(email)) {
                actionButtons = `
                    <div style="margin-top:12px; display:flex; gap:8px;">
                        <button class="btn btn-success btn-sm" onclick="event.preventDefault(); quickAction(${email.id}, 'Retry')">Retry Send</button>
                    </div>
                `;
            }
            
            item.innerHTML = `
                <div class="email-info" style="flex:1;">
                    <h4 style="margin-bottom:4px;">${escapeHtml(email.subject)}</h4>
                    <p style="color:var(--text-secondary);">${escapeHtml(email.sender)}</p>
                    ${actionButtons}
                </div>
                <div class="email-meta" style="text-align:right; display:flex; flex-direction:column; align-items:flex-end; gap:6px;">
                    <div>
                        <span class="badge badge-${priorityBadgeClass}">${escapeHtml(email.priority || 'No Priority')}</span>
                        <span class="badge badge-${statusBadgeClass(email.status)}">${displayStatus(email.status)}</span>
                    </div>
                    <span class="badge badge-black" style="opacity:0.8;">${escapeHtml(email.intent || 'Unknown Intent')}</span>
                </div>
            `;
            listDiv.appendChild(item);
        });
        
        // Update Pagination Controls
        const pagination = document.getElementById('pagination-controls');
        pagination.classList.remove('hidden');
        document.getElementById('page-info').textContent = `Page ${data.page} of ${data.total_pages || 1}`;
        document.getElementById('prev-page').disabled = data.page <= 1;
        document.getElementById('next-page').disabled = data.page >= data.total_pages;
        
    } catch (error) {
        console.error("Error fetching emails:", error);
        listDiv.innerHTML = '<p style="color: var(--danger);">Error loading emails. Is the backend running?</p>';
    }
}

// Fetch Single Email Details
async function fetchEmailDetails() {
    const params = new URLSearchParams(window.location.search);
    const id = params.get('id');
    
    if (!id) {
        if(document.querySelector('.container')) document.querySelector('.container').innerHTML = '<h2>No Email Selected</h2>';
        return;
    }
    
    try {
        const res = await fetch(`${API_URL}/emails/${id}`);
        let email = await res.json();
        email = reconcileEmailStatus(email);
        
        document.getElementById('detail-subject').textContent = email.subject;
        document.getElementById('detail-sender').textContent = email.sender;
        document.getElementById('detail-content').textContent = email.content;
        
        const intentEl = document.getElementById('detail-intent');
        intentEl.textContent = email.intent || 'Unknown';
        
        const priorityEl = document.getElementById('detail-priority');
        priorityEl.textContent = email.priority || 'Unknown';
        priorityEl.className = `badge badge-${email.priority ? email.priority.toLowerCase() : 'unprocessed'}`;

        const sentimentEl = document.getElementById('detail-sentiment');
        if (sentimentEl) {
            sentimentEl.textContent = email.sentiment || 'Unknown';
            sentimentEl.className = `badge badge-${email.sentiment ? email.sentiment.toLowerCase() : 'unprocessed'}`;
        }

        const confidence = Number(email.ai_confidence);
        const confidencePct = Number.isFinite(confidence)
            ? Math.max(0, Math.min(100, confidence <= 1 ? Math.round(confidence * 100) : Math.round(confidence)))
            : null;

        const confidencePctEl = document.getElementById('confidence-pct');
        if (confidencePctEl) {
            confidencePctEl.textContent = confidencePct === null ? '-' : `${confidencePct}%`;
        }

        const confidenceFillEl = document.getElementById('confidence-fill');
        if (confidenceFillEl) {
            confidenceFillEl.style.width = confidencePct === null ? '0%' : `${confidencePct}%`;
        }

        const reasoningEl = document.getElementById('detail-reasoning');
        if (reasoningEl) {
            reasoningEl.textContent = email.ai_reasoning || 'Reasoning was not generated for this email yet.';
        }
        
        const replyEl = document.getElementById('detail-reply');
        replyEl.textContent = email.suggested_reply || 'No reply generated.';

        const tlIntent = document.getElementById('tl-intent');
        if (tlIntent) tlIntent.textContent = email.intent ? `Classified as ${email.intent}` : 'Not classified yet';

        const tlPriority = document.getElementById('tl-priority');
        if (tlPriority) tlPriority.textContent = email.priority ? `Priority set to ${email.priority}` : 'Not assigned yet';

        const tlStatus = document.getElementById('tl-status');
        if (tlStatus) tlStatus.textContent = isPending(email) ? 'Pending approval' : displayStatus(email.status);

        const actionArea = document.getElementById('action-area');
        if (actionArea) {
            if (isPending(email)) {
                actionArea.innerHTML = `
                    <button class="btn btn-success" onclick="updateEmailStatus('Approve')" style="flex:1;">Approve & Send</button>
                    <button class="btn btn-danger btn-outline" onclick="updateEmailStatus('Reject')" style="flex:1;">Reject</button>
                `;
            } else if (isSendFailed(email)) {
                actionArea.innerHTML = `
                    <button class="btn btn-success" onclick="updateEmailStatus('Retry')" style="flex:1;">Retry Send</button>
                `;
            } else {
                actionArea.innerHTML = `<span class="badge badge-${statusBadgeClass(email.status)}" style="width:100%; justify-content:center;">Status: ${displayStatus(email.status)}</span>`;
            }
        }

        const timeline = document.getElementById('processing-timeline');
        if (timeline) {
            const senderState = normalizeStatus(email.status) === 'replied' || normalizeStatus(email.status) === 'sent'
                ? 'Sent'
                : isSendFailed(email) ? 'Failed' : 'Waiting';
            timeline.innerHTML = `
                ${timelineStep('Email Reader Agent', 'Completed', 'success')}
                ${timelineStep('Intent Agent', 'Completed', 'success')}
                ${timelineStep('Priority Agent', 'Completed', 'success')}
                ${timelineStep('Reply Agent', 'Completed', 'success')}
                ${timelineStep('Approval Agent', email.approval_status === 'approved' ? 'Approved' : email.approval_status === 'rejected' ? 'Rejected' : 'Pending', email.approval_status === 'rejected' ? 'danger' : email.approval_status === 'approved' ? 'success' : 'warning')}
                ${timelineStep('Sender Agent', senderState, senderState === 'Sent' ? 'success' : senderState === 'Failed' ? 'danger' : 'warning')}
            `;
        }
        
    } catch (error) {
        console.error("Error fetching email details:", error);
    }
}

function timelineStep(label, sub, tone = 'success') {
    const color = tone === 'danger' ? 'var(--danger)' : tone === 'warning' ? 'var(--warning)' : 'var(--success)';
    return `
        <div class="timeline-step">
            <div class="timeline-icon" style="background:${color}">
                <svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>
            </div>
            <div>
                <div class="timeline-label">${label}</div>
                <div class="timeline-sub">${sub}</div>
            </div>
        </div>
    `;
}

// Update Email Status (Approve/Reject)
async function updateEmailStatus(action) {
    const params = new URLSearchParams(window.location.search);
    const id = params.get('id');
    
    try {
        const res = await fetch(`${API_URL}/emails/${id}/status`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ action })
        });
        
        if (res.ok) {
            const result = await res.json();
            if ((action === 'Approve' || action === 'Retry') && result.delivery_status !== 'sent') {
                showToast(result.delivery_error ? `Failed to send reply: ${result.delivery_error}` : 'Failed to send reply', 'error');
                fetchEmailDetails();
            } else {
                showToast(action === 'Reject' ? 'Email rejected' : 'Reply sent successfully', 'success');
                setTimeout(() => {
                    window.location.href = 'inbox.html';
                }, 1000);
            }
        } else {
            showToast("Error updating status.", 'error');
        }
    } catch (error) {
        console.error("Error:", error);
        showToast("Network Error", 'error');
    }
}

// Workflow Animation & Processing
async function startWorkflow() {
    const btn = document.getElementById('process-btn');
    if (!btn) return;
    
    btn.disabled = true;
    btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg> Processing...`;
    
    const sleep = ms => new Promise(r => setTimeout(r, ms));
    
    // UI Elements
    const log = document.getElementById('live-log');
    if (log) log.innerHTML = '';
    
    const addLog = (msg, isSuccess = false) => {
        if (!log) return;
        const div = document.createElement('div');
        div.className = `log-item ${isSuccess ? 'success' : ''}`;
        div.innerHTML = `<span class="time">${new Date().toLocaleTimeString()}</span> <span class="msg">${msg}</span>`;
        log.appendChild(div);
        log.scrollTop = log.scrollHeight;
    };
    
    const setStatus = (id, status) => {
        const badge = document.getElementById(`agent-stat-${id}`);
        if (!badge) return;
        badge.className = `status-badge wf-${status.toLowerCase()}`;
        badge.textContent = status;
    };
    
    const setStep = (id, state) => {
        const step = document.getElementById(`step-${id}`);
        if (!step) return;
        if (state === 'running') step.classList.add('running');
        if (state === 'completed') {
            step.classList.remove('running');
            step.classList.add('completed');
        }
    };
    
    // Reset pipeline
    for (let i = 1; i <= 6; i++) {
        const s = document.getElementById(`step-${i}`);
        if (s) s.className = 'step';
        const l = document.getElementById(`line-${i}`);
        if (l) l.className = 'line';
        setStatus(i, 'Waiting');
    }
    
    if (document.getElementById('curr-subject')) {
        document.getElementById('curr-subject').textContent = '-';
        document.getElementById('curr-sender').textContent = '-';
        document.getElementById('curr-status').textContent = 'Idle';
        document.getElementById('res-intent').textContent = '-';
        document.getElementById('res-priority').textContent = '-';
        document.getElementById('res-reply').textContent = 'Waiting for agent...';
        document.getElementById('res-action').textContent = '-';
    }

    const eventSource = new EventSource(`${API_URL}/process-stream`);
    
    if (document.getElementById('step-1')) {
        setStep(1, 'running'); setStatus(1, 'Running');
        addLog('Connecting to real-time agent pipeline...');
    }
    
    eventSource.onmessage = function(e) {
        const data = JSON.parse(e.data);
        
        if (data.event === 'start_email') {
            if (document.getElementById('step-1')) {
                setStep(1, 'completed'); setStatus(1, 'Completed');
                addLog(`Fetched email: ${data.email.subject}`, true);
                if(document.getElementById('line-1')) document.getElementById('line-1').classList.add('active');
                
                document.getElementById('curr-subject').textContent = data.email.subject;
                document.getElementById('curr-sender').textContent = data.email.sender;
                document.getElementById('curr-status').textContent = 'Processing';
                document.getElementById('curr-status').className = 'val wf-badge-black';
                
                setStep(2, 'running'); setStatus(2, 'Running');
                addLog('Analyzing intent...');
            }
        } else if (data.event === 'node_complete') {
            if (!document.getElementById('step-1')) return;
            
            if (data.node === 'intent_agent') {
                setStep(2, 'completed'); setStatus(2, 'Completed');
                addLog(`Intent detected: ${data.update.intent}`, true);
                if(document.getElementById('line-2')) document.getElementById('line-2').classList.add('active');
                document.getElementById('res-intent').textContent = data.update.intent || 'N/A';
                
                setStep(3, 'running'); setStatus(3, 'Running');
                addLog('Evaluating priority...');
            } else if (data.node === 'priority_agent') {
                setStep(3, 'completed'); setStatus(3, 'Completed');
                addLog(`Priority assigned: ${data.update.priority}`, true);
                if(document.getElementById('line-3')) document.getElementById('line-3').classList.add('active');
                document.getElementById('res-priority').textContent = data.update.priority || 'N/A';
                
                setStep(4, 'running'); setStatus(4, 'Running');
                addLog('Drafting contextual reply...');
            } else if (data.node === 'sentiment_agent') {
                addLog(`Sentiment analyzed: ${data.update.sentiment}`);
            } else if (data.node === 'reply_agent') {
                setStep(4, 'completed'); setStatus(4, 'Completed');
                addLog(`Reply drafted`, true);
                if(document.getElementById('line-4')) document.getElementById('line-4').classList.add('active');
                document.getElementById('res-reply').textContent = data.update.suggested_reply || 'N/A';
                
                setStep(5, 'running'); setStatus(5, 'Running');
                addLog('Routing to approval queue...');
            }
        } else if (data.event === 'approval_complete') {
            if (document.getElementById('step-1')) {
                setStep(5, 'completed'); setStatus(5, 'Completed');
                addLog(`Queued for Human Approval`, true);
                if(document.getElementById('line-5')) document.getElementById('line-5').classList.add('active');
                document.getElementById('res-action').textContent = data.status;
                
                setStep(6, 'running'); setStatus(6, 'Waiting');
            }
        } else if (data.event === 'no_emails') {
            setStep(1, 'completed');
            setStatus(1, 'Completed');
            for (let i = 2; i <= 6; i++) setStatus(i, 'Waiting');
            if (document.getElementById('curr-status')) {
                document.getElementById('curr-status').textContent = 'No New Email';
                document.getElementById('curr-status').className = 'status-badge wf-waiting';
            }
            addLog(data.message || 'No new inbox emails found', false);
            showToast(data.message || 'No new inbox emails found', 'warning');
            eventSource.close();
            btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="5 3 19 12 5 21 5 3"/></svg> Process Emails`;
            btn.disabled = false;
            refreshLiveViews();
        } else if (data.event === 'completed') {
            addLog(data.message || 'Pipeline completed', true);
            showToast("Pipeline completed", "success");
            eventSource.close();
            btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="5 3 19 12 5 21 5 3"/></svg> Process Emails`;
            btn.disabled = false;
            refreshLiveViews();
        } else if (data.event === 'error') {
            addLog(`Error: ${data.message}`, false);
            showToast("Pipeline error", "error");
            eventSource.close();
            btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="5 3 19 12 5 21 5 3"/></svg> Process Emails`;
            btn.disabled = false;
        }
    };
    
    eventSource.onerror = function() {
        addLog('Connection closed or error occurred.', false);
        eventSource.close();
        btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="5 3 19 12 5 21 5 3"/></svg> Process Emails`;
        btn.disabled = false;
    };
}
// Fetch Approval Queue
async function fetchQueue() {
    const listDiv = document.getElementById('queue-list');
    if (!listDiv) return;
    
    try {
        const res = await fetch(`${API_URL}/emails/queue`);
        const data = await res.json();
        
        const countBadge = document.getElementById('queue-count');
        if(countBadge) countBadge.textContent = `${data.total} Pending`;
        
        listDiv.innerHTML = '';
        if (data.emails.length === 0) {
            listDiv.innerHTML = '<div class="empty-state"><h2>All Caught Up!</h2><p>No emails pending approval.</p></div>';
            return;
        }
        
        data.emails.forEach(rawEmail => {
            const email = reconcileEmailStatus(rawEmail);
            const card = document.createElement('div');
            card.className = 'queue-card';
            card.innerHTML = `
                <div class="queue-card-header">
                    <div>
                        <h4 style="margin-bottom:4px">${escapeHtml(email.subject)}</h4>
                        <span style="font-size:0.8rem; color:var(--text-secondary)">From: ${escapeHtml(email.sender)}</span>
                    </div>
                    <div style="display:flex; gap:6px;">
                        <span class="badge badge-${email.priority ? email.priority.toLowerCase() : 'unprocessed'}">${escapeHtml(email.priority || 'Unknown')}</span>
                        <span class="badge badge-black">${escapeHtml(email.intent || 'Unknown')}</span>
                    </div>
                </div>
                <div class="queue-card-body">
                    <strong>Suggested Reply:</strong><br/>
                    <div class="reply-box mt-1" style="background:var(--surface-2); border:none; padding:12px;">${escapeHtml(email.suggested_reply || 'No reply generated.')}</div>
                </div>
                <div class="queue-card-footer">
                    <a href="email-details.html?id=${email.id}" class="btn btn-outline btn-sm">View Full Context</a>
                    <div class="queue-actions">
                        <button class="btn btn-danger btn-sm" onclick="quickAction(${email.id}, 'Reject')">Reject</button>
                        <button class="btn btn-success btn-sm" onclick="quickAction(${email.id}, 'Approve')">Approve & Send</button>
                    </div>
                </div>
            `;
            listDiv.appendChild(card);
        });
        
    } catch (error) {
        console.error("Error fetching queue:", error);
        listDiv.innerHTML = '<p style="color: var(--danger);">Error loading queue.</p>';
    }
}

async function quickAction(id, action) {
    try {
        const res = await fetch(`${API_URL}/emails/${id}/status`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action })
        });
        if (res.ok) {
            const result = await res.json();
            if ((action === 'Approve' || action === 'Retry') && result.delivery_status !== 'sent') {
                showToast(result.delivery_error ? `Failed to send reply: ${result.delivery_error}` : 'Failed to send reply', 'error');
            } else {
                showToast(action === 'Reject' ? 'Email rejected' : 'Reply sent successfully', 'success');
            }
            fetchQueue();
            if (document.getElementById('inbox-summary')) fetchEmails();
            if (document.getElementById('stat-total')) fetchStats();
        } else {
            showToast("Action failed.", 'error');
        }
    } catch (e) {
        showToast("Network Error", 'error');
    }
}

// Live Polling Setup
function startLivePolling() {
    // Only poll on dashboard or inbox
    if (document.getElementById('stat-total')) {
        setInterval(fetchStats, 3000);
    }
    if (document.getElementById('inbox-summary')) {
        // Just fetch stats to update the top bar numbers live without refreshing the whole list constantly
        setInterval(async () => {
            try {
                const statsRes = await fetch(`${API_URL}/stats`);
                const stats = await statsRes.json();
                updateInboxSummary(stats.total, stats.unread, stats.high_priority, stats.pending, stats.auto_replied);
            } catch(e) {}
        }, 3000);
    }
}

// Global Initialization
document.addEventListener('DOMContentLoaded', () => {
    if (document.getElementById('stat-total')) fetchStats();
    if (document.getElementById('inbox-summary')) fetchEmails();
    if (document.getElementById('detail-subject')) fetchEmailDetails();
    if (document.getElementById('gmail-name')) fetchGmailStatus();
    
    startLivePolling();
});
