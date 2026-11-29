function switchTab(tabName) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  event.target.classList.add('active');
  document.getElementById('tab-' + tabName).classList.add('active');
  if (tabName === 'playbooks') loadPlaybooks();
  if (tabName === 'audit') loadAudit();
}

async function loadMetrics() {
  const res = await fetch('/api/metrics');
  const data = await res.json();
  document.getElementById('kpi-events').textContent = data.total_events_stored.toLocaleString();
  document.getElementById('kpi-reduction').textContent = data.alert_reduction_pct + '%';
  document.getElementById('kpi-mttd').textContent = `${data.mttd_minutes}m (vs ${data.baseline_mttd_minutes}m)`;
  document.getElementById('kpi-mttr').textContent = `${data.mttr_minutes}m (vs ${data.baseline_mttr_minutes}m)`;
}

async function loadIncidents() {
  const res = await fetch('/api/incidents');
  const incidents = await res.json();
  const container = document.getElementById('incidents-list');
  container.innerHTML = incidents.map(inc => `
    <div class="item-card">
      <div class="item-header">
        <strong>${inc.incident_id} — ${inc.priority_level}</strong>
        <span class="badge badge-high">Score: ${inc.priority_score}/100</span>
      </div>
      <p style="font-size:0.85rem; color:#cbd5e1;">${inc.title}</p>
      <p style="font-size:0.78rem; color:#94a3b8; margin:0.35rem 0;">
        Stages: ${inc.kill_chain_stages.join(' → ')}
      </p>
      <button class="btn btn-primary" onclick="investigateIncident('${inc.incident_id}')">
        Investigate with Copilot
      </button>
    </div>
  `).join('');
}

async function investigateIncident(id) {
  const out = document.getElementById('investigation-output');
  out.innerHTML = 'Running LangGraph Investigation Agent...';
  const res = await fetch(`/api/investigate/${id}`, { method: 'POST' });
  const data = await res.json();

  document.getElementById('export-buttons').classList.remove('hidden');
  document.getElementById('btn-pdf').href = `/api/reports/${id}/pdf`;
  document.getElementById('btn-docx').href = `/api/reports/${id}/docx`;

  const timelineRows = data.timeline.map(t => `
    <tr>
      <td><code>${t.event_id}</code></td>
      <td>${t.stage}</td>
      <td>${t.action}</td>
      <td><span class="badge">${t.mitre_id}</span></td>
      <td>${t.user || '-'} @ ${t.host || '-'}</td>
    </tr>
  `).join('');

  const recs = data.recommendations.map(r => `
    <li><strong>${r.playbook}(${r.target})</strong>: ${r.reason}</li>
  `).join('');

  out.innerHTML = `
    <p><strong>Summary:</strong> ${data.summary}</p>
    <p style="margin-top:0.5rem;">
      <span class="badge badge-ok">Prompt Injections Neutralized: ${data.injections_neutralized}</span>
      <span class="badge">DLP Redactions: ${data.dlp_redactions}</span>
    </p>
    <h3 style="margin-top:0.9rem; font-size:0.95rem;">Evidence-Backed Timeline</h3>
    <table>
      <thead><tr><th>Event ID</th><th>Stage</th><th>Action</th><th>MITRE</th><th>Entity</th></tr></thead>
      <tbody>${timelineRows}</tbody>
    </table>
    <h3 style="margin-top:0.9rem; font-size:0.95rem;">Recommended Response Playbooks</h3>
    <ul style="margin-left:1.2rem; margin-top:0.3rem;">${recs}</ul>
  `;
}

function setHunt(q) {
  document.getElementById('hunt-input').value = q;
  runHunt();
}

async function runHunt() {
  const q = document.getElementById('hunt-input').value;
  const out = document.getElementById('hunt-output');
  const res = await fetch('/api/hunt', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question: q })
  });
  const data = await res.json();

  if (data.status === 'BLOCKED') {
    out.innerHTML = `<span class="badge badge-high">BLOCKED BY AGENT SECURITY</span><p style="margin-top:0.5rem;">${data.reason}</p>`;
    return;
  }

  const cols = data.rows.length ? Object.keys(data.rows[0]) : [];
  const headers = cols.map(c => `<th>${c}</th>`).join('');
  const rows = data.rows.map(r => `<tr>${cols.map(c => `<td>${r[c]}</td>`).join('')}</tr>`).join('');

  out.innerHTML = `
    <p><span class="badge badge-ok">READ-ONLY SQL VALIDATED</span> <code>${data.sql}</code></p>
    <table><thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table>
  `;
}

async function loadPlaybooks() {
  const res = await fetch('/api/playbooks');
  const data = await res.json();
  document.getElementById('infra-state').textContent = JSON.stringify(data.infrastructure_state, null, 2);

  const container = document.getElementById('playbooks-list');
  if (!data.actions.length) {
    container.innerHTML = '<p class="hint">No playbooks proposed yet. Propose one on the left.</p>';
    return;
  }
  container.innerHTML = data.actions.slice().reverse().map(a => `
    <div class="item-card">
      <div class="item-header">
        <strong>${a.action_id}: ${a.playbook}(${a.target})</strong>
        <span class="badge">${a.status}</span>
      </div>
      <p style="font-size:0.8rem; color:#94a3b8;">${a.reason}</p>
      <div class="btn-group">
        ${a.status === 'PENDING_APPROVAL' ? `<button class="btn btn-success" onclick="approvePb('${a.action_id}')">Approve (Analyst)</button>` : ''}
        ${a.status === 'APPROVED' ? `<button class="btn btn-primary" onclick="executePb('${a.action_id}')">Execute</button>` : ''}
        ${a.status === 'EXECUTED' ? `<button class="btn btn-danger" onclick="rollbackPb('${a.action_id}')">Rollback</button>` : ''}
      </div>
    </div>
  `).join('');
}

async function proposePlaybook() {
  const playbook = document.getElementById('pb-type').value;
  const target = document.getElementById('pb-target').value;
  const reason = document.getElementById('pb-reason').value;
  await fetch('/api/playbooks/propose', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ playbook, target, reason })
  });
  loadPlaybooks();
}

async function approvePb(id) {
  await fetch(`/api/playbooks/${id}/approve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ analyst_id: 'soc_lead_zain' })
  });
  loadPlaybooks();
}

async function executePb(id) {
  await fetch(`/api/playbooks/${id}/execute`, { method: 'POST' });
  loadPlaybooks();
}

async function rollbackPb(id) {
  await fetch(`/api/playbooks/${id}/rollback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ analyst_id: 'soc_lead_zain', reason: 'Analyst rollback via UI' })
  });
  loadPlaybooks();
}

async function scanPhishing() {
  const subject = document.getElementById('phish-subject').value;
  const body = document.getElementById('phish-body').value;
  const url = document.getElementById('phish-url').value;
  const res = await fetch('/api/phishing/scan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ subject, body, url })
  });
  const data = await res.json();
  const audit = data.email_audit;
  const urlInfo = data.url_analysis;

  document.getElementById('phishing-output').innerHTML = `
    <p><strong>Email Verdict:</strong> <span class="badge ${audit.is_phishing ? 'badge-high' : 'badge-ok'}">${audit.is_phishing ? 'PHISHING' : 'BENIGN'} (${Math.round(audit.confidence * 100)}%)</span>
       ${audit.is_urdulish ? '<span class="badge badge-med">UrduLish Detected</span>' : ''}</p>
    <p style="margin-top:0.4rem;"><strong>Rationale:</strong> ${audit.chain_of_thought_rationale}</p>
    ${urlInfo ? `<hr style="margin:0.8rem 0; border-color:#334155;"/><p><strong>URL Risk:</strong> ${Math.round(urlInfo.malicious_probability * 100)}%</p><p style="white-space:pre-line; margin-top:0.4rem;">${urlInfo.employee_explanation}</p>` : ''}
  `;
}

async function loadAudit() {
  const res = await fetch('/api/audit');
  const entries = await res.json();
  const rows = entries.map(e => `
    <tr>
      <td>${e.timestamp}</td>
      <td>${e.actor} (${e.role})</td>
      <td>${e.action}</td>
      <td><span class="badge">${e.status}</span></td>
    </tr>
  `).join('');
  document.getElementById('audit-output').innerHTML = `
    <table><thead><tr><th>Timestamp</th><th>Actor</th><th>Action</th><th>Status</th></tr></thead><tbody>${rows}</tbody></table>
  `;
}

loadMetrics();
loadIncidents();
