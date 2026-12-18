const dashboardIcons = {"user": "<svg class=\"icon\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"7\" r=\"4\"/><path d=\"M4 22v-3a8 8 0 0 1 16 0v3z\"/></svg>", "bot": "<svg class=\"icon\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"3\" y=\"6\" width=\"18\" height=\"15\" rx=\"5\"/><path d=\"M12 2v4M1 12h2m18 0h2M8 12h.01M16 12h.01M8 17h8\"/></svg>"};
/* ─────────────────────────────────────────────────────────
   CodeMedic AI — Frontend Engine (app.js)
   Features:
   - Code Quality Analyzer (Static AST, Radon, Flake8, Complexity, Scoring)
   - AI-Powered Recommendations & "Improve My Code" Side-by-Side Diff
   - Private conversation and quality report history
   - Debugger Chat with Groq LPU & Markdown Syntax Highlighting
   - Standalone Python Syntax Checker
───────────────────────────────────────────────────────── */

// ── HTML Escaping & Markdown Parser ──────────────────────

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function renderMarkdown(raw) {
  const lines = raw.split('\n');
  const out = [];
  let inCode = false;
  let codeLang = '';
  let codeBuffer = [];

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const fenceMatch = line.match(/^```(\w*)/);

    if (fenceMatch && !inCode) {
      inCode = true;
      codeLang = fenceMatch[1] || 'plaintext';
      codeBuffer = [];
      continue;
    }

    if (inCode) {
      if (line.trim() === '```') {
        const rawCode = codeBuffer.join('\n');
        const escapedCode = escapeHtml(rawCode);
        out.push(`
          <div class="code-wrapper">
            <div class="code-header">
              <span class="code-lang">${escapeHtml(codeLang)}</span>
              <button class="copy-btn" onclick="copySnippet(this)">📋 Copy</button>
            </div>
            <pre><code class="language-${escapeHtml(codeLang)}">${escapedCode}</code></pre>
          </div>
        `);
        inCode = false;
        codeBuffer = [];
      } else {
        codeBuffer.push(line);
      }
      continue;
    }

    const trimmed = line.trim();

    if (/^---+$/.test(trimmed)) {
      out.push('<hr class="reply-divider">');
      continue;
    }

    if (trimmed.startsWith('# ')) {
      out.push(`<h2 class="md-h3">${renderInline(escapeHtml(trimmed.slice(2)))}</h2>`);
      continue;
    }
    if (trimmed.startsWith('### ')) {
      out.push(`<h4 class="md-h4">${renderInline(escapeHtml(trimmed.slice(4)))}</h4>`);
      continue;
    }
    if (trimmed.startsWith('## ')) {
      out.push(`<h3 class="md-h3">${renderInline(escapeHtml(trimmed.slice(3)))}</h3>`);
      continue;
    }

    if (/^[\*\-] /.test(trimmed)) {
      const content = renderInline(escapeHtml(trimmed.replace(/^[\*\-] /, '')));
      if (!out.length || !out[out.length - 1].startsWith('<ul')) {
        out.push(`<ul class="md-list"><li>${content}</li>`);
      } else {
        out[out.length - 1] += `<li>${content}</li>`;
      }
      continue;
    }

    const numMatch = trimmed.match(/^(\d+)\.\s+(.*)/);
    if (numMatch) {
      const content = renderInline(escapeHtml(numMatch[2]));
      if (!out.length || !out[out.length - 1].startsWith('<ol')) {
        out.push(`<ol class="md-ol"><li>${content}</li>`);
      } else {
        out[out.length - 1] += `<li>${content}</li>`;
      }
      continue;
    }

    if (out.length && out[out.length - 1].startsWith('<ul') && !trimmed.startsWith('* ') && !trimmed.startsWith('- ')) {
      out[out.length - 1] += '</ul>';
    }
    if (out.length && out[out.length - 1].startsWith('<ol') && !numMatch) {
      out[out.length - 1] += '</ol>';
    }

    if (!trimmed) {
      out.push('<div class="md-gap"></div>');
      continue;
    }

    out.push(`<p class="md-p">${renderInline(escapeHtml(line))}</p>`);
  }

  if (inCode && codeBuffer.length) {
    const rawCode = codeBuffer.join('\n');
    out.push(`
      <div class="code-wrapper">
        <div class="code-header">
          <span class="code-lang">${escapeHtml(codeLang)}</span>
          <button class="copy-btn" onclick="copySnippet(this)">📋 Copy</button>
        </div>
        <pre><code class="language-${escapeHtml(codeLang)}">${escapeHtml(rawCode)}</code></pre>
      </div>
    `);
  }
  if (out.length && out[out.length - 1].startsWith('<ul') && !out[out.length - 1].endsWith('</ul>')) {
    out[out.length - 1] += '</ul>';
  }
  if (out.length && out[out.length - 1].startsWith('<ol') && !out[out.length - 1].endsWith('</ol>')) {
    out[out.length - 1] += '</ol>';
  }

  return out.join('');
}

function renderInline(escaped) {
  escaped = escaped.replace(/\*\*(.+?)\*\*/g, '<strong class="md-strong">$1</strong>');
  escaped = escaped.replace(/`([^`]+)`/g, '<code class="md-code">$1</code>');
  return escaped;
}

window.copySnippet = function (btn) {
  const codeEl = btn.closest('.code-wrapper')?.querySelector('code');
  if (!codeEl) return;
  const text = codeEl.innerText || codeEl.textContent;
  navigator.clipboard.writeText(text).then(() => {
    const original = btn.textContent;
    btn.textContent = '✓ Copied!';
    btn.classList.add('copied');
    setTimeout(() => {
      btn.textContent = original;
      btn.classList.remove('copied');
    }, 1800);
  });
};

// ── Application State ────────────────────────────────────

let STORAGE_KEY = 'codemedic_active_session';
let sessionId = crypto.randomUUID();
let currentAccount = null;
const nativeFetch = window.fetch.bind(window);
window.fetch = async (...args) => {
  const response = await nativeFetch(...args);
  if (response.status === 401) window.location.replace('/login');
  return response;
};
let isBusy = false;
let currentQualityAnalysis = null;
let currentQualityIssues = [];

// ── DOM Element Cache ────────────────────────────────────

const chatEl           = document.querySelector('#chat');
const messageInput     = document.querySelector('#message');
const sendBtn          = document.querySelector('#send');
const newChatBtn       = document.querySelector('#newChat');
const sessionListEl    = document.querySelector('#sessionList');
const reportListEl     = document.querySelector('#reportList');
const refreshSessions  = document.querySelector('#refreshSessions');
const refreshReports   = document.querySelector('#refreshReports');

// ── Tab Navigation ───────────────────────────────────────

function switchTab(targetTab) {
  const titles = {chat: 'Python Debugger', syntax: 'Syntax Checker', quality: 'Code Quality', knowledge: 'Knowledge Base'};
  document.getElementById('workspaceTitle').textContent = titles[targetTab] || 'Workspace';
  document.querySelectorAll('.side-extra').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.nav-pill, .nav-tab').forEach(t => {
    t.classList.toggle('active', t.dataset.tab === targetTab && !t.hasAttribute('data-dashboard')); t.setAttribute('aria-selected', String(t.classList.contains('active')));
  });
  document.querySelectorAll('.tab-pane, .tab-content').forEach(c => {
    c.classList.toggle('active', c.id === targetTab + 'Tab');
  });

  const sessionSec = document.getElementById('sessionSection');
  const qualitySec = document.getElementById('qualityHistorySection');

  if (targetTab === 'quality') {
    if (sessionSec) sessionSec.style.display = 'none';
    if (qualitySec) qualitySec.style.display = '';
    loadQualityReportsList();
  } else if (targetTab === 'syntax') {
    if (sessionSec) sessionSec.style.display = 'none';
    if (qualitySec) qualitySec.style.display = 'none';
  } else {
    if (sessionSec) sessionSec.style.display = '';
    if (qualitySec) qualitySec.style.display = 'none';
  }
}

document.querySelectorAll('.nav-pill, .nav-tab').forEach(tab => {
  tab.addEventListener('click', () => { switchTab(tab.dataset.tab); if(tab.hasAttribute('data-dashboard')) { document.querySelector('.side-navigation [data-tab=chat]:not([data-dashboard])').classList.remove('active'); tab.classList.add('active'); } });
});

// ── Chat Session History (SQLite DB) ──────────────────────

async function loadSessionsList() {
  try {
    const res = await fetch('/api/sessions');
    if (!res.ok) throw new Error('Failed to fetch sessions');
    const data = await res.json();
    const sessions = data.sessions || [];

    if (!sessions.length) {
      sessionListEl.innerHTML = '<p class="no-sessions">No previous chats recorded yet.</p>';
      return;
    }

    sessionListEl.innerHTML = sessions.map(s => {
      const isActive = s.session_id === sessionId;
      const cleanTitle = s.title ? s.title.replace(/\n+/g, ' ').trim() : 'Debugging Session';
      const displayTitle = cleanTitle.length > 34 ? cleanTitle.slice(0, 34) + '…' : cleanTitle;

      let timeLabel = '';
      if (s.last_active) {
        try {
          const d = new Date(s.last_active);
          timeLabel = d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
        } catch { /* skip */ }
      }

      return `
        <div class="session-item ${isActive ? 'active' : ''}" data-id="${escapeHtml(s.session_id)}">
          <div class="session-info" title="${escapeHtml(cleanTitle)}">
            <span class="session-icon">💬</span>
            <span class="session-label">${escapeHtml(displayTitle)}</span>
          </div>
          <div class="session-meta-wrap">
            ${timeLabel ? `<span class="session-date">${timeLabel}</span>` : ''}
            <button class="session-del-btn" title="Delete conversation" data-del="${escapeHtml(s.session_id)}">✕</button>
          </div>
        </div>
      `;
    }).join('');

    sessionListEl.querySelectorAll('.session-info').forEach(el => {
      el.addEventListener('click', () => {
        const sid = el.closest('.session-item').dataset.id;
        selectSession(sid);
      });
    });

    sessionListEl.querySelectorAll('.session-del-btn').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const sid = btn.dataset.del;
        if (!confirm('Are you sure you want to delete this conversation?')) return;
        await deleteSession(sid);
      });
    });

  } catch (err) {
    sessionListEl.innerHTML = '<p class="no-sessions">Could not load sessions.</p>';
  }
}

async function deleteSession(sid) {
  try {
    const res = await fetch('/api/history/' + encodeURIComponent(sid), { method: 'DELETE' });
    if (!res.ok) throw new Error('Delete failed');
    if (sid === sessionId) {
      startNewConversation();
    } else {
      await loadSessionsList();
    }
  } catch (err) {
    alert('Error deleting session: ' + err.message);
  }
}

async function selectSession(sid) {
  if (sid === sessionId && !chatEl.querySelector('.welcome')) return;
  sessionId = sid;
  sessionStorage.setItem(STORAGE_KEY, sessionId);
  switchTab('chat');
  await renderActiveSessionHistory();
  await loadSessionsList();
}

function startNewConversation() {
  sessionId = crypto.randomUUID();
  sessionStorage.setItem(STORAGE_KEY, sessionId);
  switchTab('chat');
  renderWelcomeScreen();
  loadSessionsList();
  messageInput.value = '';
  messageInput.focus();
}

if (newChatBtn) newChatBtn.addEventListener('click', startNewConversation);
const topbarNewChatBtn = document.getElementById('topbarNewChat');
if (topbarNewChatBtn) topbarNewChatBtn.addEventListener('click', startNewConversation);
if (refreshSessions) refreshSessions.addEventListener('click', loadSessionsList);

// ── Chat Rendering ───────────────────────────────────────

function renderWelcomeScreen() {
  chatEl.innerHTML = `<div class="welcome example-conversation"><div class="example-label">EXAMPLE CONVERSATION</div><div class="example-user"><span class="message-avatar">${dashboardIcons.user}</span><div><p>Why is this code giving an error?</p>${renderMarkdown('```python\ndef divide(a, b):\n    return a / b\n\nprint(divide(10, 0))\n```')}</div></div><div class="example-assistant"><span class="message-avatar bot-avatar">${dashboardIcons.bot}</span><div class="example-answer"><strong>CodeMedic AI</strong><p>The code raises a <b>ZeroDivisionError</b> because you are dividing by zero (b = 0).<br>In Python, division by zero is not allowed.</p><h3>♧ &nbsp; Fixed Code:</h3>${renderMarkdown('```python\ndef divide(a, b):\n    if b == 0:\n        return None\n    return a / b\n\nprint(divide(10, 0))\n```')}</div></div></div>`;
  chatEl.querySelectorAll('pre code').forEach(el => { if(window.hljs) hljs.highlightElement(el); });
}

function addMessageBubble(role, content, id = null, ms = null, feedback = null, isHtml = false) {
  const welcome = chatEl.querySelector('.welcome');
  if (welcome) welcome.remove();

  const bubble = document.createElement('div');
  bubble.className = 'message ' + role;

  if ((role === 'assistant' && isHtml) || role === 'user') {
    bubble.innerHTML = role === 'user' ? renderMarkdown(content) : content;
    bubble.querySelectorAll('pre code').forEach(codeBlock => {
      if (window.hljs) window.hljs.highlightElement(codeBlock);
    });
  } else {
    bubble.textContent = content;
  }

  if (role === 'assistant') {
    const meta = document.createElement('div');
    meta.className = 'meta';

    const timeStr = ms != null ? ` · ${(ms / 1000).toFixed(2)}s` : '';
    meta.innerHTML = `<span class="author">CodeMedic AI${timeStr}</span>`;

    if (id) {
      const votes = document.createElement('span');
      votes.className = 'feedback';
      for (const [rating, label, hint] of [[1, '👍', 'Helpful fix'], [-1, '👎', 'Not helpful']]) {
        const btn = document.createElement('button');
        btn.textContent = label;
        btn.title = hint;
        if (feedback === rating) btn.classList.add('selected');
        btn.onclick = async () => {
          try {
            const res = await fetch('/api/feedback', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ session_id: sessionId, message_id: id, rating })
            });
            if (!res.ok) throw new Error('Could not save feedback');
            votes.querySelectorAll('button').forEach(b => b.classList.remove('selected'));
            btn.classList.add('selected');
          } catch (err) {
            alert(err.message);
          }
        };
        votes.append(btn);
      }
      meta.append(votes);
    }
    bubble.append(meta);
  }

  chatEl.append(bubble);
  chatEl.scrollTop = chatEl.scrollHeight;
  return bubble;
}

async function sendMessage(text) {
  if (!text.trim() || isBusy) {
    if (!text) messageInput.focus();
    return;
  }

  isBusy = true;
  sendBtn.disabled = true;

  addMessageBubble('user', text, null, null, null, false);
  messageInput.value = '';
  messageInput.style.height = '';

  const loader = addMessageBubble('assistant', '◌ Analyzing code and diagnosing issue…', null, null, null, false);

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, session_id: sessionId, use_cloud: useCloud })
    });

    const data = await response.json();
    loader.remove();

    if (!response.ok) {
      throw new Error(data.detail || `Server error (${response.status})`);
    }

    if (data.provider === 'offline') setCloud(false);
    const answer = addMessageBubble('assistant', renderMarkdown(data.reply), data.message_id, data.response_time_ms, null, true);
    if (data.provider === 'offline' && data.reply.includes('Python ·')) {
      const open = document.createElement('button');
      open.className = 'pill-sample';
      open.textContent = 'View smells and reasoning trees';
      open.onclick = () => {
        const source = text.match(/```(?:python|py)?[ \t]*\r?\n([\s\S]*?)```/i)?.[1] ?? text;
        const input = document.getElementById('qualityCodeInput');
        if (input.value && input.value !== source && !confirm('Replace the current quality editor contents?')) return;
        input.value = source;
        switchTab('quality');
        runQualityBtn.click();
      };
      answer.append(open);
    }
    await loadSessionsList();
    updateDashboardCounts();

  } catch (err) {
    if (loader) loader.remove();
    addMessageBubble('assistant', `⚠ ${err.message}`, null, null, null, false);
  } finally {
    isBusy = false;
    sendBtn.disabled = false;
    messageInput.focus();
  }
}

async function renderActiveSessionHistory() {
  chatEl.innerHTML = '';
  try {
    const res = await fetch('/api/history/' + encodeURIComponent(sessionId));
    if (!res.ok) throw new Error('Failed to load history');
    const data = await res.json();
    const msgs = data.messages || [];

    if (!msgs.length) {
      renderWelcomeScreen();
      return;
    }

    for (const m of msgs) {
      if (m.role === 'user') {
        addMessageBubble('user', m.content, null, null, null, false);
      } else {
        addMessageBubble('assistant', renderMarkdown(m.content), m.id, m.response_time_ms, m.feedback, true);
      }
    }
  } catch {
    renderWelcomeScreen();
  }
}

function bindSuggestionButtons() {
  document.querySelectorAll('[data-prompt]').forEach(btn => {
    btn.addEventListener('click', () => {
      const prompt = btn.dataset.prompt;
      sendMessage(prompt);
    });
  });
}

// ── CODE QUALITY ANALYZER ENGINE ─────────────────────────

const QUALITY_SAMPLES = {
  proof: 'def divide(a, b):\n    return a / b\n\n\nprint(divide(10, 0))\n',
  smelly: `def process_user_data(userData, defaultRoles=[]):
    temp = 100
    res = []
    if userData != None:
        if len(userData) > 0:
            if "admin" in userData:
                if userData["active"] == True:
                    print("Admin active user")
    try:
        eval("userData['score'] + 10")
    except:
        pass
    return res`,

  complex: `def find_pairs_with_sum(numbers, target):
    \"\"\"Finds all index pairs summing to target with nested loops.\"\"\"
    pairs = []
    for i in range(len(numbers)):
        for j in range(len(numbers)):
            if i != j and numbers[i] + numbers[j] == target:
                pairs.append((i, j))
    return pairs`,

  clean: `def calculate_order_total(items: list[dict], tax_rate: float = 0.05) -> float:
    \"\"\"
    Calculates the final order total including applied sales tax.

    Args:
        items: List of dictionary records containing 'price' and 'quantity'.
        tax_rate: Fractional tax rate (default is 0.05).

    Returns:
        float: Computed grand total rounded to two decimal places.
    \"\"\"
    if not items:
        return 0.0

    subtotal = sum(item["price"] * item["quantity"] for item in items if "price" in item and "quantity" in item)
    return round(subtotal * (1.0 + tax_rate), 2)`
};

// Sample buttons
document.querySelectorAll('[data-quality-sample]').forEach(btn => {
  btn.addEventListener('click', () => {
    const key = btn.dataset.qualitySample;
    const code = QUALITY_SAMPLES[key] || '';
    const input = document.getElementById('qualityCodeInput');
    input.value = code;
    input.focus();
  });
});

document.getElementById('clearQualityCode')?.addEventListener('click', () => {
  document.getElementById('qualityCodeInput').value = '';
  document.getElementById('qualityResultsArea').style.display = 'none';
  document.getElementById('viewQualityReport').hidden = true;
  document.getElementById('downloadQualityReport').hidden = true;
  currentQualityAnalysis = null;
  document.getElementById('qualityStatusMsg').textContent = 'Paste Python code to generate a quality report.';
  document.getElementById('qualityCodeInput').focus();
});

// Run Quality Analysis
const runQualityBtn = document.getElementById('runQualityAnalysis');
if (runQualityBtn) {
  runQualityBtn.addEventListener('click', async () => {
    const code = document.getElementById('qualityCodeInput').value;
    const statusMsg = document.getElementById('qualityStatusMsg');
    const resultsArea = document.getElementById('qualityResultsArea');
    const lang = document.getElementById('qualityLangSelect').value;

    if (!code) {
      statusMsg.textContent = '⚠ Please paste source code to analyze.';
      statusMsg.style.color = 'var(--high)';
      document.getElementById('qualityCodeInput').focus();
      return;
    }

    runQualityBtn.disabled = true;
    runQualityBtn.textContent = 'Generating report…';
    statusMsg.innerHTML = '<span class="spin">◌</span> Running static analysis, calculating complexity & checking local fixes…';
    statusMsg.style.color = 'var(--metallic-lavender)';

    try {
      const res = await fetch('/api/code-quality/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code, language: lang, use_cloud: useCloud })
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Analysis request failed');
      }

      currentQualityAnalysis = data;
      currentQualityIssues = data.detected_issues || [];

      renderQualityDashboard(data);
      resultsArea.style.display = 'flex';
      resultsArea.scrollIntoView({ behavior: 'smooth', block: 'start' });
      document.getElementById('viewQualityReport').hidden = false;
      document.getElementById('downloadQualityReport').hidden = false;

      statusMsg.textContent = `✓ Report ready: ${data.quality_score}/100 · ${data.quality_grade} · ${data.total_issues} issue(s)${data.report_id ? ' · Saved as #' + data.report_id : ' · Not saved; download a copy'}`;
      statusMsg.style.color = 'var(--success)';

      // Refresh past reports list
      loadQualityReportsList();
      updateDashboardCounts();

    } catch (err) {
      statusMsg.textContent = `⚠ ${err.message}`;
      statusMsg.style.color = 'var(--crit)';
    } finally {
      runQualityBtn.disabled = false;
      runQualityBtn.textContent = '✦ Generate quality report';
    }
  });
}

document.getElementById('qualityCodeInput').addEventListener('keydown', event => {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    if (!runQualityBtn.disabled) runQualityBtn.click();
  }
});
document.getElementById('viewQualityReport').addEventListener('click', () => {
  document.getElementById('qualityResultsArea').scrollIntoView({behavior:'smooth', block:'start'});
});
document.getElementById('downloadQualityReport').addEventListener('click', () => {
  const report = currentQualityAnalysis;
  if (!report) return;
  const metrics = report.complexity_metrics || {};
  const text = [
    '# CodeMedic AI — Code Quality Report', '',
    `Score: ${report.quality_score}/100 (${report.quality_grade})`,
    `Language: ${report.language || 'python'}`,
    `Maintainability index: ${report.maintainability_index}/100`,
    `Cyclomatic complexity: ${metrics.cyclomatic_complexity}`,
    `Estimated time complexity: ${metrics.time_complexity}`,
    `Estimated space complexity: ${metrics.space_complexity}`, '',
    ...(report.repair ? [report.repair.explanation, ...report.repair.improvements_made,
      '## Proof by contradiction', ...report.repair.proofs, '## Proposed Python', '```python',
      report.repair.improved_code, '```', '## Reasoning trees', '```json',
      JSON.stringify({forward:report.repair.forward, backward:report.repair.backward}, null, 2), '```'] : []),
    '## Detected issues',
    ...(report.detected_issues || []).map(issue => `- [${issue.severity}] ${issue.line ? 'Line ' + issue.line + ': ' : ''}${issue.title}\n  ${issue.explanation || ''}\n  Suggested fix: ${issue.suggested_improvement || ''}`),
    '', '## Recommendations', ...(report.ai_recommendations || []).map(item => '- ' + item),
    '', 'Complexity estimates are static heuristics. Your code was not executed.'
  ].join('\n');
  const url = URL.createObjectURL(new Blob([text], {type:'text/markdown;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = `codemedic-quality-report${report.report_id ? '-' + report.report_id : ''}.md`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

function renderQualityDashboard(data) {
  // 1. Overall Score & Circular Dial
  const score = data.quality_score;
  const grade = data.quality_grade;
  document.getElementById('scoreValue').textContent = score;

  // Grade badge styling
  const gradeBadge = document.getElementById('gradeBadge');
  gradeBadge.textContent = grade;
  gradeBadge.className = 'grade-pill';
  if (score >= 90) gradeBadge.classList.add('grade-excellent');
  else if (score >= 75) gradeBadge.classList.add('grade-good');
  else if (score >= 50) gradeBadge.classList.add('grade-needs');
  else gradeBadge.classList.add('grade-poor');

  // Animated SVG circle (circumference = 2 * PI * 50 ≈ 314.15)
  const circle = document.getElementById('scoreCircleProgress');
  const circumference = 314.15;
  const offset = circumference - (score / 100) * circumference;
  circle.style.strokeDashoffset = offset;
  if (score >= 90) circle.style.stroke = 'var(--success)';
  else if (score >= 75) circle.style.stroke = 'var(--metallic-periwinkle)';
  else if (score >= 50) circle.style.stroke = 'var(--high)';
  else circle.style.stroke = 'var(--crit)';

  // 2. Maintainability Index
  const mi = data.maintainability_index;
  document.getElementById('miValue').textContent = mi.toFixed(1);
  const miBar = document.getElementById('miBar');
  miBar.style.width = Math.min(100, Math.max(0, mi)) + '%';
  document.getElementById('miRankBadge').textContent = `Rank ${data.maintainability_rank || 'A'}`;

  // 3. Cyclomatic Complexity
  const comp = data.complexity_metrics || {};
  document.getElementById('ccValue').textContent = comp.cyclomatic_complexity || '1.0';
  document.getElementById('ccRankBadge').textContent = `Rank ${comp.cyclomatic_rank || 'A'}`;
  document.getElementById('nestingValue').textContent = `Max control nesting: ${comp.max_nesting_depth || 0} levels`;

  // 4. Time & Space Complexity
  document.getElementById('timeComplexityVal').textContent = comp.time_complexity || 'O(1)';
  document.getElementById('spaceComplexityVal').textContent = comp.space_complexity || 'O(1)';
  document.getElementById('timeComplexityNotes').textContent = comp.time_complexity_notes || 'Static estimate';

  // 5. Transparent Weighted Scoring Breakdown
  const b = data.scoring_breakdown || {};
  document.getElementById('scoreReadVal').textContent = `${b.readability ?? 80}%`;
  document.getElementById('scoreReadBar').style.width = `${b.readability ?? 80}%`;

  document.getElementById('scoreMaintVal').textContent = `${b.maintainability ?? 75}%`;
  document.getElementById('scoreMaintBar').style.width = `${b.maintainability ?? 75}%`;

  document.getElementById('scoreCompVal').textContent = `${b.complexity ?? 85}%`;
  document.getElementById('scoreCompBar').style.width = `${b.complexity ?? 85}%`;

  document.getElementById('scoreStandVal').textContent = `${b.coding_standards ?? 70}%`;
  document.getElementById('scoreStandBar').style.width = `${b.coding_standards ?? 70}%`;

  document.getElementById('scoreStructVal').textContent = `${b.code_structure ?? 65}%`;
  document.getElementById('scoreStructBar').style.width = `${b.code_structure ?? 65}%`;

  // 6. AI Recommendations
  const recs = data.ai_recommendations || [];
  const recsListEl = document.getElementById('aiRecommendationsList');
  if (recs.length) {
    recsListEl.innerHTML = recs.map(r => `<li>${escapeHtml(r)}</li>`).join('');
  } else {
    recsListEl.innerHTML = '<li>Code is well-structured and aligns with standard practices.</li>';
  }

  // 7. Detected Issues & Filters
  renderIssuesList('all');

  renderEvidence(data);
  // Reset Diff Area
  document.getElementById('diffArea').style.display = 'none';
}

function renderIssuesList(filterSeverity) {
  const issues = currentQualityIssues || [];
  const issuesListEl = document.getElementById('issuesList');

  // Counts
  const critCount = issues.filter(i => i.severity === 'Critical').length;
  const highCount = issues.filter(i => i.severity === 'High').length;
  const medCount  = issues.filter(i => i.severity === 'Medium').length;
  const lowCount  = issues.filter(i => i.severity === 'Low').length;

  document.getElementById('issuesTotalBadge').textContent = issues.length;
  document.getElementById('countCrit').textContent = critCount;
  document.getElementById('countHigh').textContent = highCount;
  document.getElementById('countMed').textContent  = medCount;
  document.getElementById('countLow').textContent  = lowCount;

  // Filter
  const filtered = filterSeverity === 'all'
    ? issues
    : issues.filter(i => i.severity === filterSeverity);

  if (!filtered.length) {
    issuesListEl.innerHTML = `
      <div class="no-issues-found">
        ✓ No ${filterSeverity === 'all' ? 'code quality' : filterSeverity} issues detected!
      </div>
    `;
    return;
  }

  issuesListEl.innerHTML = filtered.map(issue => `
    <div class="issue-card sev-${escapeHtml(issue.severity)}">
      <div class="issue-top-row">
        <span class="sev-chip">${escapeHtml(issue.severity)}</span>
        ${issue.line ? `<span class="line-chip">Line ${issue.line}</span>` : ''}
        <span class="issue-title">${escapeHtml(issue.title)}</span>
      </div>
      <div class="issue-body-row">
        <div><strong>Explanation:</strong> ${escapeHtml(issue.explanation)}</div>
        <div class="issue-subtext"><strong>Why it's a problem:</strong> ${escapeHtml(issue.why_problem)}</div>
        <div class="issue-fix-text"><strong>Suggested Fix:</strong> ${escapeHtml(issue.suggested_improvement)}</div>
      </div>
    </div>
  `).join('');
}

// Issue filter buttons
document.querySelectorAll('.issue-filter-btn').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.issue-filter-btn').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    renderIssuesList(tab.dataset.filter);
  });
});

// ── "Improve My Code" Action ─────────────────────────────

const improveBtn = document.getElementById('btnImproveCode');
if (improveBtn) {
  improveBtn.addEventListener('click', async () => {
    const code = document.getElementById('qualityCodeInput').value;
    if (!code) return;

    improveBtn.disabled = true;
    improveBtn.innerHTML = '<span class="spin">◌</span> Rechecking Python…';

    try {
      const res = await fetch('/api/code-quality/improve', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code,
          language: 'python',
          issues: currentQualityIssues
        })
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Refactoring failed');

      // Populate diff area
      const diffArea = document.getElementById('diffArea');
      document.getElementById('diffOriginalCode').textContent = data.original_code;
      document.getElementById('diffImprovedCode').textContent = data.improved_code;

      const explEl = document.getElementById('improvedExplanationArea');
      const improvementsHtml = (data.improvements_made || []).map(item => `<li>✓ ${escapeHtml(item)}</li>`).join('');
      explEl.innerHTML = `
        <strong>Refactoring Strategy:</strong>
        <p style="margin: 4px 0 8px;">${escapeHtml(data.explanation)}</p>
        <ul style="margin: 0; padding-left: 18px; color: var(--success); font-size: 11px;">
          ${improvementsHtml}
        </ul>
      `;

      diffArea.style.display = 'flex';
      diffArea.scrollIntoView({ behavior: 'smooth', block: 'start' });

      // Highlight syntax with highlight.js
      if (window.hljs) {
        document.querySelectorAll('#diffArea pre code').forEach(el => {
          window.hljs.highlightElement(el);
        });
      }

    } catch (err) {
      alert('Could not improve code: ' + err.message);
    } finally {
      improveBtn.disabled = false;
      improveBtn.innerHTML = '<span>✦</span> Review local fixes';
    }
  });
}

document.getElementById('copyImprovedCodeBtn')?.addEventListener('click', () => {
  const code = document.getElementById('diffImprovedCode')?.textContent;
  if (!code) return;
  navigator.clipboard.writeText(code).then(() => {
    const btn = document.getElementById('copyImprovedCodeBtn');
    const orig = btn.textContent;
    btn.textContent = '✓ Copied!';
    setTimeout(() => { btn.textContent = orig; }, 1800);
  });
});

// ── Quality Reports History List ─────────────────────────

async function loadQualityReportsList() {
  if (!reportListEl) return;
  try {
    const res = await fetch('/api/code-quality/reports');
    if (!res.ok) return;
    const data = await res.json();
    const reports = data.reports || [];

    if (!reports.length) {
      reportListEl.innerHTML = '<p class="no-sessions">No previous reports recorded yet.</p>';
      return;
    }

    reportListEl.innerHTML = reports.map(r => {
      let timeLabel = '';
      if (r.created_at) {
        try {
          const d = new Date(r.created_at);
          timeLabel = d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
        } catch { /* skip */ }
      }
      const score = r.quality_score;
      const snippet = (r.snippet || 'Report #' + r.id).replace(/\n+/g, ' ').trim();

      return `
        <div class="session-item" data-report-id="${r.id}">
          <div class="session-info" title="Report #${r.id}: Score ${score}/100">
            <span class="session-icon">✦</span>
            <span class="session-label">#${r.id} (${score} pts) ${escapeHtml(snippet)}</span>
          </div>
          ${timeLabel ? `<span class="session-date">${timeLabel}</span>` : ''}
        </div>
      `;
    }).join('');

    reportListEl.querySelectorAll('.session-item').forEach(el => {
      el.addEventListener('click', async () => {
        const rid = el.dataset.reportId;
        await loadSavedReport(rid);
      });
    });

  } catch {
    reportListEl.innerHTML = '<p class="no-sessions">Could not load reports.</p>';
  }
}

async function loadSavedReport(reportId) {
  try {
    const res = await fetch('/api/code-quality/reports/' + encodeURIComponent(reportId));
    if (!res.ok) throw new Error('Report not found');
    const r = await res.json();
    const analysis = r.analysis_data;

    document.getElementById('qualityCodeInput').value = r.source_code || '';
    currentQualityAnalysis = analysis;
    currentQualityIssues = analysis.detected_issues || [];
    currentQualityAnalysis.report_id = r.id || reportId;
    document.getElementById('qualityStatusMsg').textContent = `✓ Saved report #${reportId}: ${analysis.quality_score}/100 · ${analysis.quality_grade} · ${analysis.total_issues} issue(s)`;
    document.getElementById('qualityStatusMsg').style.color = 'var(--success)';

    renderQualityDashboard(analysis);
    document.getElementById('qualityResultsArea').style.display = 'flex';
    document.getElementById('viewQualityReport').hidden = false;
    document.getElementById('downloadQualityReport').hidden = false;
    document.getElementById('qualityResultsArea').scrollIntoView({ behavior: 'smooth', block: 'start' });

  } catch (err) {
    alert(err.message);
  }
}

if (refreshReports) refreshReports.addEventListener('click', loadQualityReportsList);

// ── Python Syntax Checker Logic ──────────────────────────

const SAMPLE_CODES = {
  missing_colon: `def find_max(numbers)
    if not numbers:
        return None
    return max(numbers)`,

  indentation: `def greet(name):
print("Hello, " + name)
    return True`,

  unmatched_paren: `def calculate_area(radius):
    pi = 3.14159
    area = pi * (radius ** 2
    return area`,

  valid: `def calculate_average(numbers: list[float]) -> float:
    """Safely calculates the arithmetic mean of numbers."""
    if not numbers:
        return 0.0
    return sum(numbers) / len(numbers)`
};

document.querySelectorAll('[data-sample]').forEach(btn => {
  btn.addEventListener('click', () => {
    const type = btn.dataset.sample;
    const code = SAMPLE_CODES[type] || '';
    const input = document.querySelector('#codeInput');
    input.value = code;
    input.focus();
  });
});

document.querySelector('#checkCode')?.addEventListener('click', async () => {
  const code = document.querySelector('#codeInput').value;
  const resultEl = document.querySelector('#syntaxResult');

  if (!code.trim()) {
    resultEl.className = 'syntax-result error';
    resultEl.innerHTML = '<span class="result-icon">⚠</span> Please paste or write some Python code to inspect.';
    return;
  }

  resultEl.className = 'syntax-result checking';
  resultEl.innerHTML = '<span class="result-icon spin">◌</span> Parsing Python AST…';

  try {
    const response = await fetch('/api/check-python', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail);
    const checksKey = 'codemedic_checks_' + currentAccount.id;
    localStorage.setItem(checksKey, Number(localStorage.getItem(checksKey) || 0) + 1);
    updateDashboardCounts();

    if (data.valid) {
      resultEl.className = 'syntax-result success';
      resultEl.innerHTML = `
        <div class="result-row">
          <span class="result-icon">✓</span>
          <div>
            <strong>Syntax is Valid</strong>
            <p>${escapeHtml(data.message)}</p>
          </div>
        </div>
      `;
    } else {
      const lineText = data.line ? `Line ${data.line}${data.column ? `, column ${data.column}` : ''}` : '';
      let snippetHtml = '';
      if (data.text) {
        const caret = data.column ? '\n' + ' '.repeat(Math.max(0, (data.column || 1) - 1)) + '^' : '';
        snippetHtml = `<pre class="error-snippet">${escapeHtml(data.text.trimEnd())}${escapeHtml(caret)}</pre>`;
      }

      resultEl.className = 'syntax-result error';
      resultEl.innerHTML = `
        <div class="result-row">
          <span class="result-icon">✗</span>
          <div>
            <strong>SyntaxError: ${escapeHtml(data.message || 'Parsing failed')}</strong>
            ${lineText ? `<p class="error-meta">${escapeHtml(lineText)}</p>` : ''}
            ${snippetHtml}
          </div>
        </div>
      `;
    }
  } catch (err) {
    resultEl.className = 'syntax-result error';
    resultEl.innerHTML = `<span class="result-icon">⚠</span> ${escapeHtml(err.message)}`;
  }
});

document.querySelector('#clearCode')?.addEventListener('click', () => {
  document.querySelector('#codeInput').value = '';
  const resultEl = document.querySelector('#syntaxResult');
  resultEl.className = 'syntax-result idle';
  resultEl.innerHTML = `
    <div class="result-idle">
      <span class="result-icon">◎</span>
      <span>Click <strong>Check Syntax</strong> to parse the code. Detailed error lines, column numbers, and diagnostics will appear here.</span>
    </div>
  `;
  document.querySelector('#codeInput').focus();
});

// ── Keyboard & Input Handling ────────────────────────────

sendBtn?.addEventListener('click', () => sendMessage(messageInput.value));

messageInput?.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendMessage(messageInput.value);
  }
});

messageInput?.addEventListener('input', () => {
  messageInput.style.height = 'auto';
  messageInput.style.height = Math.min(messageInput.scrollHeight, 180) + 'px';
});

// ── Initial Bootstrap ────────────────────────────────────

const cloudMode = document.getElementById('cloudMode');
let useCloud = false;
let cloudProvider = null;

function setCloud(enabled) {
  useCloud = enabled;
  cloudMode.setAttribute('aria-checked', String(enabled));
  cloudMode.textContent = enabled ? cloudProvider + ' · API on' : 'Local · API off';
  cloudMode.title = enabled ? 'Switch to local Python analysis' : 'Local Python analysis. No API key used.';
}

cloudMode.onclick = async () => {
  if (useCloud) return setCloud(false);
  await checkHealthBadge();
  if (!cloudProvider) {
    alert('Local mode is active. No cloud provider is available. You can debug Python and generate reports without a key.');
    return;
  }
  if (confirm('Enable ' + cloudProvider + ' for this page? Chat messages, recent conversation history and code samples for recommendations will be sent to this provider.')) {
    setCloud(true);
  }
};

async function checkHealthBadge() {
  try {
    const res = await fetch('/api/health', {cache:'no-store'});
    cloudProvider = res.ok ? (await res.json()).cloud_provider : null;
  } catch {
    cloudProvider = null;
  }
}

(async function init() {
  try {
    const response = await fetch('/api/auth/me');
    if (!response.ok) return;
    currentAccount = (await response.json()).user;
    document.getElementById('accountName').textContent = currentAccount.username;
    document.getElementById('accountAvatar').textContent = currentAccount.username[0].toUpperCase();
    STORAGE_KEY = 'codemedic_active_session_' + currentAccount.id;
    sessionId = sessionStorage.getItem(STORAGE_KEY) || crypto.randomUUID();
    sessionStorage.setItem(STORAGE_KEY, sessionId);
  } catch {
    window.location.replace('/login');
    return;
  }
  await checkHealthBadge();
  await loadSessionsList();
  await renderActiveSessionHistory();
  await updateDashboardCounts();
})();

document.getElementById('logoutButton').addEventListener('click', async event => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const response = await fetch('/api/auth/logout', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'});
    if (!response.ok) throw new Error('Could not log out. Please try again.');
    sessionStorage.removeItem(STORAGE_KEY);
    window.location.replace('/login');
  } catch(error) {
    button.disabled = false;
    alert(error.message);
  }
});
window.addEventListener('pageshow', event => {
  if (event.persisted) fetch('/api/auth/me');
});

// Dashboard navigation and local workspace activity.
document.querySelectorAll('[data-go]').forEach(el => el.addEventListener('click', () => switchTab(el.dataset.go)));
document.getElementById('historyJump').addEventListener('click', () => {
  panelLayout.rightCollapsed = false;
  panelLayout.focus = false;
  applyPanelLayout();
  switchTab('chat'); document.querySelectorAll('.side-navigation .active').forEach(el => el.classList.remove('active'));
  document.getElementById('historyJump').classList.add('active');
  document.querySelector('.recent-panel').classList.add('highlight-panel');
  document.getElementById('searchConversations').focus();
  setTimeout(() => document.querySelector('.recent-panel').classList.remove('highlight-panel'), 1800);
});
async function openKnowledge() {
  switchTab('knowledge');
  document.getElementById('knowledgeJump').classList.add('active');
  try { const r = await fetch('/api/knowledge'); if(!r.ok) throw new Error('Could not load the guide.');
    document.getElementById('knowledgeContent').innerHTML = renderMarkdown((await r.json()).content);
  } catch(e) { document.getElementById('knowledgeContent').textContent = e.message; }
}
document.getElementById('knowledgeJump').addEventListener('click', openKnowledge);
document.getElementById('knowledgeQuick').addEventListener('click', openKnowledge);
document.getElementById('searchConversations').addEventListener('input', e => {
  const q=e.target.value.toLowerCase(); document.querySelectorAll('#sessionList .session-item').forEach(el => el.hidden=!el.textContent.toLowerCase().includes(q));
});
document.getElementById('attachCode').addEventListener('click', () => document.getElementById('codeFile').click());
document.getElementById('codeFile').addEventListener('change', async e => {
  const file=e.target.files[0]; if(!file) return;
  if(file.size>50000) { alert('Choose a code file smaller than 50 KB.'); e.target.value=''; return; }
  messageInput.value += (messageInput.value ? '\n\n' : '') + '```' + file.name.split('.').pop() + '\n' + await file.text() + '\n```';
  messageInput.dispatchEvent(new Event('input')); messageInput.focus(); e.target.value='';
});
async function updateDashboardCounts(){
  document.getElementById('checksCount').textContent=currentAccount ? localStorage.getItem('codemedic_checks_' + currentAccount.id)||'0' : '0';
  try {const r=await fetch('/api/sessions'); if(r.ok) document.getElementById('queriesCount').textContent=((await r.json()).sessions||[]).length;} catch{}
  try {const r=await fetch('/api/code-quality/reports'); if(r.ok) document.getElementById('reportsCount').textContent=((await r.json()).reports||[]).length;} catch{}
  try {const r=await fetch('/api/dashboard'); if(r.ok) document.getElementById('repairsCount').textContent=(await r.json()).replies;} catch{}
}

// Workspace controls apply to every tab and retain the user's panel preference.
let savedPanelLayout = {};
try { savedPanelLayout = JSON.parse(localStorage.getItem('codemedic_panel_layout') || '{}') || {}; } catch {}
const panelLayout = {
  leftCollapsed: savedPanelLayout.leftCollapsed === true,
  rightCollapsed: savedPanelLayout.rightCollapsed === true,
  leftWidth: Number.isFinite(savedPanelLayout.leftWidth) ? Math.max(160, Math.min(420, savedPanelLayout.leftWidth)) : 240,
  rightWidth: Number.isFinite(savedPanelLayout.rightWidth) ? Math.max(240, Math.min(520, savedPanelLayout.rightWidth)) : 335,
  focus: false
};
function applyPanelLayout(persist = true) {
  const shell = document.querySelector('.vexora-body');
  const leftCollapsed = panelLayout.leftCollapsed || panelLayout.focus;
  const rightCollapsed = panelLayout.rightCollapsed || panelLayout.focus;
  shell.classList.toggle('navigation-collapsed', leftCollapsed);
  shell.classList.toggle('activity-collapsed', rightCollapsed);
  shell.classList.toggle('focus-mode', panelLayout.focus);
  const available = shell.clientWidth - 460;
  const railVisible = window.innerWidth > 950 && !rightCollapsed;
  const leftWidth = leftCollapsed ? 68 : Math.min(panelLayout.leftWidth, Math.max(160, available - (railVisible ? 240 : 0)));
  const rightWidth = Math.min(panelLayout.rightWidth, Math.max(240, available - leftWidth));
  shell.style.setProperty('--navigation-width', leftWidth + 'px');
  shell.style.setProperty('--activity-width', rightWidth + 'px');
  const leftButton = document.getElementById('toggleNavigation');
  const rightButton = document.getElementById('toggleActivity');
  leftButton.setAttribute('aria-expanded', String(!leftCollapsed));
  leftButton.title = leftCollapsed ? 'Expand navigation' : 'Collapse navigation';
  rightButton.setAttribute('aria-expanded', String(!rightCollapsed));
  rightButton.title = rightCollapsed ? 'Show activity panel' : 'Hide activity panel';
  document.getElementById('toggleFocus').setAttribute('aria-pressed', String(panelLayout.focus));
  document.getElementById('focusLabel').textContent = panelLayout.focus ? 'Exit focus' : 'Focus mode';
  document.querySelectorAll('.side-navigation button').forEach(button => {
    button.title = button.textContent.trim();
    button.setAttribute('aria-label', button.textContent.trim());
  });
  if (persist) {
    try { localStorage.setItem('codemedic_panel_layout', JSON.stringify({leftCollapsed: panelLayout.leftCollapsed, rightCollapsed: panelLayout.rightCollapsed, leftWidth: panelLayout.leftWidth, rightWidth: panelLayout.rightWidth})); } catch {}
  }
  requestAnimationFrame(positionPanelHandles);
}
document.getElementById('toggleNavigation').addEventListener('click', () => {
  const wasCollapsed = panelLayout.leftCollapsed || panelLayout.focus;
  if (panelLayout.focus) panelLayout.rightCollapsed = true;
  panelLayout.focus = false;
  panelLayout.leftCollapsed = !wasCollapsed;
  applyPanelLayout();
});
document.getElementById('toggleActivity').addEventListener('click', () => {
  const wasCollapsed = panelLayout.rightCollapsed || panelLayout.focus;
  if (panelLayout.focus) panelLayout.leftCollapsed = true;
  panelLayout.focus = false;
  panelLayout.rightCollapsed = !wasCollapsed;
  applyPanelLayout();
});
document.getElementById('toggleFocus').addEventListener('click', () => {
  panelLayout.focus = !panelLayout.focus;
  applyPanelLayout();
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && panelLayout.focus) {
    panelLayout.focus = false;
    applyPanelLayout();
    document.getElementById('toggleFocus').focus();
  }
});

// Pointer-captured splitters support mouse, touch, and keyboard resizing.
const panelShell = document.querySelector('.vexora-body');
const panelHandles = {};
let activePanelDrag = null;
function positionPanelHandles() {
  const bounds = panelShell.getBoundingClientRect();
  const nav = document.getElementById('navigationPanel').getBoundingClientRect();
  const main = document.querySelector('.vexora-main').getBoundingClientRect();
  if (!panelHandles.left) return;
  panelHandles.left.style.left = (nav.right - bounds.left + 4) + 'px';
  panelHandles.right.style.left = (panelLayout.rightCollapsed ? bounds.width - 12 : main.right - bounds.left + 4) + 'px';
  for (const side of ['left', 'right']) {
    const collapsed = panelLayout[side + 'Collapsed'];
    panelHandles[side].setAttribute('aria-valuenow', collapsed ? 0 : Math.round(document.getElementById(side === 'left' ? 'navigationPanel' : 'activityPanel').getBoundingClientRect().width));
    panelHandles[side].setAttribute('aria-valuetext', collapsed ? 'Collapsed. Drag inward to expand.' : 'Drag to resize. Drag outward to minimize.');
  }
}
function resizePanel(side, width, persist = false) {
  const minimum = side === 'left' ? 160 : 240;
  const threshold = side === 'left' ? 110 : 160;
  const otherVisible = side === 'left'
    ? (window.innerWidth > 950 && !panelLayout.rightCollapsed ? document.getElementById('activityPanel').getBoundingClientRect().width : 0)
    : document.getElementById('navigationPanel').getBoundingClientRect().width;
  const maximum = Math.max(minimum, Math.min(side === 'left' ? 420 : 520, panelShell.clientWidth - otherVisible - 460));
  panelLayout[side + 'Collapsed'] = width < threshold;
  if (width >= threshold) panelLayout[side + 'Width'] = Math.max(minimum, Math.min(maximum, width));
  applyPanelLayout(persist);
}
for (const side of ['left', 'right']) {
  const handle = document.createElement('div');
  handle.id = side + 'PanelResize';
  handle.className = 'panel-resize-handle panel-resize-' + side;
  handle.tabIndex = 0;
  handle.setAttribute('role', 'separator');
  handle.setAttribute('aria-orientation', 'vertical');
  handle.setAttribute('aria-label', 'Resize ' + (side === 'left' ? 'navigation' : 'activity') + ' panel');
  handle.setAttribute('aria-controls', side === 'left' ? 'navigationPanel' : 'activityPanel');
  handle.setAttribute('aria-valuemin', '0');
  handle.setAttribute('aria-valuemax', side === 'left' ? '420' : '520');
  handle.title = 'Drag to resize or minimize · Double-click to reset';
  panelHandles[side] = handle;
  panelShell.append(handle);
  handle.addEventListener('pointerdown', event => {
    if (event.button !== 0 || panelLayout.focus) return;
    event.preventDefault();
    handle.focus();
    const panel = document.getElementById(side === 'left' ? 'navigationPanel' : 'activityPanel');
    activePanelDrag = {side, pointerId: event.pointerId, x: event.clientX, width: panelLayout[side + 'Collapsed'] ? (side === 'left' ? 68 : 0) : panel.getBoundingClientRect().width};
    handle.setPointerCapture(event.pointerId);
    document.body.classList.add('resizing-panels');
    handle.classList.add('dragging');
  });
  handle.addEventListener('pointermove', event => {
    if (!activePanelDrag || activePanelDrag.side !== side || activePanelDrag.pointerId !== event.pointerId) return;
    const delta = (event.clientX - activePanelDrag.x) * (side === 'left' ? 1 : -1);
    resizePanel(side, activePanelDrag.width + delta);
  });
  function finishDrag(event) {
    if (!activePanelDrag || activePanelDrag.side !== side || activePanelDrag.pointerId !== event.pointerId) return;
    activePanelDrag = null;
    document.body.classList.remove('resizing-panels');
    handle.classList.remove('dragging');
    if (handle.hasPointerCapture(event.pointerId)) handle.releasePointerCapture(event.pointerId);
    applyPanelLayout();
  }
  handle.addEventListener('pointerup', finishDrag);
  handle.addEventListener('pointercancel', finishDrag);
  handle.addEventListener('lostpointercapture', finishDrag);
  handle.addEventListener('dblclick', () => resizePanel(side, side === 'left' ? 240 : 335, true));
  handle.addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End', 'Enter'].includes(event.key)) return;
    event.preventDefault();
    const width = panelLayout[side + 'Collapsed'] ? 0 : Number(handle.getAttribute('aria-valuenow'));
    if (event.key === 'Home') resizePanel(side, 0, true);
    else if (event.key === 'End' || event.key === 'Enter') resizePanel(side, side === 'left' ? 240 : 335, true);
    else {
      const delta = (event.key === 'ArrowRight' ? 1 : -1) * (side === 'left' ? 1 : -1) * (event.shiftKey ? 50 : 20);
      resizePanel(side, width === 0 && delta > 0 ? (side === 'left' ? 160 : 240) : width + delta, true);
    }
  });
}
new ResizeObserver(() => positionPanelHandles()).observe(panelShell);
window.addEventListener('resize', () => applyPanelLayout(false));
applyPanelLayout();

function renderEvidence(report) {
  const panel = document.getElementById('repairEvidence');
  const repair = report.repair;
  panel.hidden = !repair;
  if (!repair) return;
  const list = items => items.map(item => `<p>${escapeHtml(item)}</p>`).join('');
  panel.innerHTML = `
    <div class="trace-heading"><strong>Local repair</strong><span>Recheck · ${repair.after_score}/100 · ${repair.remaining.length} remaining</span></div>
    ${repair.syntax_changes.length ? '<p>Initial metrics use the first compilable version after syntax repair.</p>' : ''}
    ${list(repair.improvements_made)}
    <p>${escapeHtml(repair.explanation)}</p>
    <details ${repair.improvements_made.length ? 'open' : ''}><summary>Proposed Python</summary>
      <pre>${escapeHtml(repair.improved_code)}</pre>
      <button type="button">Copy code</button></details>
    <h3>Proof by contradiction</h3>${list(repair.proofs)}
    <section class="reason-map" aria-label="Reasoning trees">
      <div class="map-bar">
        <div class="map-tabs">
          <button type="button" data-mode="forward">Forward tree</button>
          <button type="button" data-mode="backward">Backward tree</button>
        </div>
        <div class="map-pages">
          <button type="button" data-step="-1" aria-label="Previous branches">‹</button>
          <output></output>
          <button type="button" data-step="1" aria-label="Next branches">›</button>
          <button type="button" data-expand title="Expand graph" aria-label="Expand graph">⛶</button>
        </div>
      </div>
      <div class="map-scroll"><div class="map-plot"></div></div>
      <div class="map-info" aria-live="polite"></div>
    </section>
    ${report.total_issues > 100 ? '<p>Trees show the first 100 findings.</p>' : ''}
    <details><summary>Remaining findings (${repair.remaining.length})</summary>
      ${list(repair.remaining.map(i => `L${i.line} · ${i.title} — ${i.suggested_improvement}`))}</details>
    <details class="stored-tree"><summary>How the trees are stored · JSON</summary>
      <p>Each saved report stores both roots in SQLite under code_quality_reports.analysis_json → repair. Each node has a label and an ordered list of children. Empty lists mark leaves.</p>
      <pre></pre></details>`;
  mountReasonMap(panel.querySelector('.reason-map'), repair);
  const button = panel.querySelector('details button');
  button.onclick = async () => {
    try { await navigator.clipboard.writeText(repair.improved_code); button.textContent = 'Copied'; }
    catch { button.textContent = 'Select the code above to copy'; }
  };
  const stored = panel.querySelector('.stored-tree');
  stored.ontoggle = () => {
    if (stored.open) stored.querySelector('pre').textContent = JSON.stringify({
      forward:repair.forward, backward:repair.backward
    }, null, 2);
  };
}

// Page by root-to-leaf paths. Shared nodes keep their identity across paths.
function layoutReasonTree(root, start, count) {
  const paths = [];
  function walk(node, trail) {
    const path = [...trail, node];
    if (!node.children.length) paths.push(path);
    else node.children.forEach(child => walk(child, path));
  }
  walk(root, []);
  const visible = paths.slice(start, start + count);
  const positions = new Map();
  visible.forEach((path, column) => path.forEach((node, depth) => {
    const x = (column + 0.5) * 1000 / visible.length;
    if (!positions.has(node)) {
      positions.set(node, {node, depth, first:x, parent:positions.get(path[depth-1]), id:positions.size});
    }
    positions.get(node).x = (positions.get(node).first + x) / 2;
  }));
  return {nodes:[...positions.values()], total:paths.length, columns:visible.length};
}

function mountReasonMap(map, repair) {
  const dialog = document.createElement('dialog');
  dialog.className = 'map-dialog';
  dialog.setAttribute('aria-label', 'Expanded reasoning tree');
  map.after(dialog);
  const expand = map.querySelector('[data-expand]');
  dialog.onclose = () => {
    dialog.before(map);
    expand.textContent = '⛶';
    expand.setAttribute('aria-label', expand.title = 'Expand graph');
    expand.focus({preventScroll:true});
  };
  const plot = map.querySelector('.map-plot');
  const info = map.querySelector('.map-info');
  const scroller = map.querySelector('.map-scroll');
  let mode = 'forward', start = 0, nodes, columns;
  function select(id) {
    const node = nodes[id];
    const path = new Set();
    for (let n = node; n; n = n.parent) path.add(n.id);
    plot.querySelectorAll('[data-node]').forEach(el => {
      const index = Number(el.dataset.node);
      el.classList.toggle('on-path', path.has(index));
      if (el.tagName === 'BUTTON') el.setAttribute('aria-pressed', String(index === id));
    });
    info.innerHTML = `<b>${escapeHtml(node.kind)}</b><div>${escapeHtml(node.node.label)}</div>`;
  }
  const pageSize = () => Math.max(2, Math.min(4, Math.floor(scroller.clientWidth / 190)));
  function draw() {
    const capacity = pageSize();
    const layout = layoutReasonTree(repair[mode], start, capacity);
    nodes = layout.nodes;
    columns = layout.columns;
    const forward = mode === 'forward';
    const levels = forward ? ['Source','Finding','Evidence','Action'] : ['Goal','Check','Reason','Evidence'];
    const height = 110 + Math.max(...nodes.map(n => n.depth)) * 126;
    const edges = [], cards = [];
    nodes.forEach(n => {
      const label = n.node.label;
      const summary = label.startsWith('Recheck ·');
      n.kind = summary ? 'Recheck' : label.startsWith('SyntaxError') ? 'Syntax' : levels[n.depth] || 'Detail';
      const kind = n.kind.toLowerCase();
      const top = 17 + n.depth * 126;
      if (n.parent) {
        const from = top - 48, mid = top - 24;
        edges.push(`<path data-node="${n.id}" vector-effect="non-scaling-stroke"
          d="M${n.parent.x} ${from} C${n.parent.x} ${mid + 9} ${n.x} ${mid - 9} ${n.x} ${top - 6}"/>`);
      }
      const title = n.depth ? label : forward ? 'Python source' : 'Verify the repair';
      cards.push(`<button type="button" class="map-node kind-${kind} ${n.depth ? 'child-node' : 'root-node'} ${nodes.some(c => c.parent === n) ? 'has-output' : ''}"
        data-node="${n.id}" title="${escapeHtml(label)}" style="left:${n.x/10}%;top:${top}px">
        <small>${n.kind}</small><span>${escapeHtml(title)}</span></button>`);
    });
    map.dataset.direction = mode;
    map.querySelectorAll('[data-mode]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
    map.querySelector('output').textContent = `${start + 1}–${start + columns} of ${layout.total}`;
    map.querySelector('[data-step="-1"]').disabled = !start;
    map.querySelector('[data-step="1"]').disabled = start + columns >= layout.total;
    plot.style.cssText = `--cols:${columns};height:${height}px;min-width:${columns * 171}px`;
    plot.innerHTML = `<svg aria-hidden="true" viewBox="0 0 1000 ${height}" preserveAspectRatio="none">${edges.join('')}</svg>${cards.join('')}`;
    scroller.scrollLeft = 0;
    select(nodes.find(n => !nodes.some(c => c.parent === n)).id);
  }
  map.onclick = event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button === expand) {
      if (dialog.open) return dialog.close();
      dialog.append(map);
      expand.textContent = '×';
      expand.setAttribute('aria-label', expand.title = 'Close graph');
      dialog.showModal();
      expand.focus();
      return;
    }
    if (button.dataset.node !== undefined) return select(Number(button.dataset.node));
    if (button.dataset.mode) {
      mode = button.dataset.mode;
      start = 0;
    } else {
      start = Math.max(0, start + Number(button.dataset.step) * pageSize());
    }
    draw();
  };
  draw();
  const observer = new ResizeObserver(() => {
    if (!map.isConnected) return observer.disconnect();
    if (!scroller.clientWidth) return;
    const next = pageSize();
    if (next !== map.capacity) {
      map.capacity = next;
      start = Math.floor(start / next) * next;
      draw();
    }
  });
  observer.observe(scroller);
}
