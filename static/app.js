/* ── State ───────────────────────────────────────────────────────────────── */

let currentRemoteId = null;
let currentTab = 'control';

/* ── API helpers ─────────────────────────────────────────────────────────── */

async function api(method, path, body) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== undefined) opts.body = JSON.stringify(body);
  const res = await fetch('/api' + path, opts);
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error || res.statusText);
  return json;
}

const get  = path        => api('GET',    path);
const post = (path, body)=> api('POST',   path, body);
const put  = (path, body)=> api('PUT',    path, body);
const del  = path        => api('DELETE', path);

/* ── Init ────────────────────────────────────────────────────────────────── */

document.addEventListener('DOMContentLoaded', () => {
  loadRemotes();
  bindSidebar();
  bindTabs();
  bindModals();
  bindLearnForm();
  bindImportExport();
  bindSchedulePanel();
});

/* ── Sidebar ─────────────────────────────────────────────────────────────── */

function bindSidebar() {
  document.getElementById('btn-new-remote').addEventListener('click', () => {
    document.getElementById('form-new-remote').reset();
    showModal('modal-remote');
  });
  document.getElementById('btn-presets').addEventListener('click', openPresets);
  document.getElementById('btn-delete-remote').addEventListener('click', deleteCurrentRemote);
}

async function deleteCurrentRemote() {
  if (!currentRemoteId) return;
  if (!confirm('确认删除该遥控器及所有按键？')) return;
  await del('/remotes/' + currentRemoteId);
  currentRemoteId = null;
  document.getElementById('remote-header').hidden = true;
  ['btn-import', 'btn-export', 'btn-delete-remote', 'btn-add-button',
   'btn-start-learn', 'btn-new-schedule'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = true;
  });
  loadRemotes();
}

async function loadRemotes() {
  const remotes = await get('/remotes');
  const ul = document.getElementById('remote-list');
  ul.innerHTML = '';
  remotes.forEach(r => {
    const li = document.createElement('li');
    li.textContent = r.name;
    li.dataset.id = r.id;
    if (r.id === currentRemoteId) li.classList.add('active');
    li.addEventListener('click', () => selectRemote(r));
    ul.appendChild(li);
  });
}

function selectRemote(r) {
  currentRemoteId = r.id;
  document.getElementById('remote-name').textContent = r.name;
  document.getElementById('remote-desc').textContent = r.description || '';
  document.getElementById('remote-header').removeAttribute('hidden');

  // Enable action buttons that require a selection
  ['btn-import', 'btn-export', 'btn-delete-remote', 'btn-add-button', 'btn-start-learn',
   'btn-new-schedule'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = false;
  });

  document.querySelectorAll('#remote-list li').forEach(li =>
    li.classList.toggle('active', Number(li.dataset.id) === r.id));

  if (currentTab === 'control')  loadButtons();
  if (currentTab === 'schedule') loadSchedules();
}

/* ── Tabs ────────────────────────────────────────────────────────────────── */

function bindTabs() {
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      currentTab = btn.dataset.tab;
      document.querySelectorAll('.tab-btn').forEach(b =>
        b.classList.toggle('active', b === btn));
      document.querySelectorAll('.tab-panel').forEach(p =>
        p.classList.toggle('active', p.id === 'panel-' + currentTab));
      if (currentTab === 'control'  && currentRemoteId) loadButtons();
      if (currentTab === 'schedule' && currentRemoteId) loadSchedules();
    });
  });
}

/* ── Control panel ───────────────────────────────────────────────────────── */

async function loadButtons() {
  if (!currentRemoteId) return;
  const buttons = await get('/remotes/' + currentRemoteId + '/buttons');
  renderButtonGrid(buttons);
}

function renderButtonGrid(buttons) {
  const grid = document.getElementById('button-grid');
  const emptyEl = document.getElementById('button-grid-empty');

  // Remove all ir-btn children, keep empty hint
  grid.querySelectorAll('.ir-btn').forEach(el => el.remove());

  if (!buttons.length) {
    if (emptyEl) emptyEl.style.display = '';
    return;
  }
  if (emptyEl) emptyEl.style.display = 'none';

  const maxCol = Math.max(...buttons.map(b => b.col), 2) + 1;
  grid.style.gridTemplateColumns = `repeat(${maxCol}, 80px)`;

  buttons.sort((a, b) => a.row - b.row || a.col - b.col).forEach(btn => {
    const el = document.createElement('button');
    el.className = 'ir-btn';
    el.style.background = btn.color;
    el.style.gridColumn = btn.col + 1;
    el.style.gridRow    = btn.row + 1;
    el.textContent = btn.label;
    el.title = btn.name;

    const x = document.createElement('button');
    x.className = 'delete-btn';
    x.innerHTML = '&times;';
    x.title = '删除按键';
    x.addEventListener('click', async e => {
      e.stopPropagation();
      if (!confirm(`删除按键「${btn.label}」？`)) return;
      await del('/buttons/' + btn.id);
      loadButtons();
    });
    el.appendChild(x);

    el.addEventListener('click', async () => {
      try {
        await post('/buttons/' + btn.id + '/send');
        el.style.opacity = '.45';
        setTimeout(() => (el.style.opacity = ''), 200);
      } catch (e) { alert('发送失败: ' + e.message); }
    });
    grid.appendChild(el);
  });
}

// "新增按钮" in control panel opens modal
document.getElementById('btn-add-button').addEventListener('click', () => {
  document.getElementById('form-new-button').reset();
  showModal('modal-button');
});

/* ── Learn panel ─────────────────────────────────────────────────────────── */

function bindLearnForm() {
  document.getElementById('learn-form').addEventListener('submit', e => {
    e.preventDefault();
    startLearn();
  });
  document.getElementById('btn-cancel-learn').addEventListener('click', () => {
    setLearnStatus('', '');
    document.getElementById('btn-cancel-learn').style.display = 'none';
    document.getElementById('btn-start-learn').disabled = false;
  });
}

function startLearn() {
  if (!currentRemoteId) return alert('请先选择遥控器');
  const name  = document.getElementById('learn-btn-name').value.trim();
  const label = document.getElementById('learn-btn-label').value.trim();
  if (!name || !label) return alert('请填写按键名称和显示标签');

  document.getElementById('btn-start-learn').disabled = true;
  document.getElementById('btn-cancel-learn').style.display = '';
  setLearnStatus('waiting', '正在等待红外信号，请按下实体遥控器按键...');

  fetch('/api/remotes/' + currentRemoteId + '/learn', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, label }),
  }).then(async res => {
    const reader  = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const chunks = buf.split('\n\n');
      buf = chunks.pop();
      for (const chunk of chunks) {
        const em = chunk.match(/^event: (\w+)/m);
        const dm = chunk.match(/^data: (.+)/m);
        if (!em || !dm) continue;
        const data = JSON.parse(dm[1]);
        if (em[1] === 'waiting') {
          setLearnStatus('waiting', data.message);
        } else if (em[1] === 'captured') {
          setLearnStatus('success', '✓ ' + data.message);
          document.getElementById('btn-cancel-learn').style.display = 'none';
          document.getElementById('btn-start-learn').disabled = false;
          loadButtons();
        } else if (em[1] === 'error') {
          setLearnStatus('error', '✗ ' + data.message);
          document.getElementById('btn-cancel-learn').style.display = 'none';
          document.getElementById('btn-start-learn').disabled = false;
        }
      }
    }
  }).catch(e => {
    setLearnStatus('error', '通信错误: ' + e.message);
    document.getElementById('btn-cancel-learn').style.display = 'none';
    document.getElementById('btn-start-learn').disabled = false;
  });
}

function setLearnStatus(cls, msg) {
  const el = document.getElementById('learn-status');
  el.className = 'status-box' + (cls ? ' ' + cls : '');
  el.textContent = msg;
}

/* ── Schedule panel ──────────────────────────────────────────────────────── */

function bindSchedulePanel() {
  document.getElementById('btn-new-schedule').addEventListener('click', async () => {
    if (!currentRemoteId) return alert('请先选择遥控器');
    document.getElementById('form-schedule').reset();
    document.getElementById('schedule-edit-id').value = '';
    await populateButtonSelect();
    showModal('modal-schedule');
  });
}

async function loadSchedules() {
  const schedules = await get('/schedules');
  const tbody = document.getElementById('schedule-tbody');
  // Clear except static empty row
  tbody.querySelectorAll('tr:not(#schedule-empty-row)').forEach(r => r.remove());
  const emptyRow = document.getElementById('schedule-empty-row');
  if (schedules.length === 0) {
    if (emptyRow) emptyRow.style.display = '';
    return;
  }
  if (emptyRow) emptyRow.style.display = 'none';

  schedules.forEach(s => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${s.label || '-'}</td>
      <td>${s.button_label}</td>
      <td><code>${s.cron_expr}</code></td>
      <td>
        <label class="toggle" title="${s.enabled ? '已启用' : '已禁用'}">
          <input type="checkbox" ${s.enabled ? 'checked' : ''}
            onchange="toggleSchedule(${s.id}, this.checked)">
          <span class="slider"></span>
        </label>
      </td>
      <td>
        <button class="btn btn-sm btn-danger" onclick="deleteSchedule(${s.id})">删除</button>
      </td>`;
    tbody.appendChild(tr);
  });
}

async function toggleSchedule(id, enabled) {
  await put('/schedules/' + id, { enabled: enabled ? 1 : 0 });
}

async function deleteSchedule(id) {
  if (!confirm('确认删除该定时任务？')) return;
  await del('/schedules/' + id);
  loadSchedules();
}

async function populateButtonSelect() {
  const sel = document.getElementById('schedule-button');
  sel.innerHTML = '<option value="">— 请选择按钮 —</option>';
  if (!currentRemoteId) return;
  const buttons = await get('/remotes/' + currentRemoteId + '/buttons');
  buttons.forEach(b => {
    const opt = document.createElement('option');
    opt.value = b.id;
    opt.textContent = b.label;
    sel.appendChild(opt);
  });
}

/* ── Modals ──────────────────────────────────────────────────────────────── */

function bindModals() {
  // New remote form
  document.getElementById('btn-confirm-new-remote').addEventListener('click', async () => {
    const name = document.getElementById('new-remote-name').value.trim();
    const desc = document.getElementById('new-remote-desc').value.trim();
    if (!name) return alert('名称不能为空');
    try {
      const { id } = await post('/remotes', { name, description: desc });
      closeModal('modal-remote');
      await loadRemotes();
      selectRemote({ id, name, description: desc });
    } catch (e) { alert(e.message); }
  });

  // New button form
  document.getElementById('btn-confirm-new-button').addEventListener('click', async () => {
    if (!currentRemoteId) return;
    const name  = document.getElementById('new-btn-name').value.trim();
    const label = document.getElementById('new-btn-label').value.trim();
    if (!name || !label) return alert('名称和标签不能为空');
    try {
      await post('/remotes/' + currentRemoteId + '/buttons', { name, label });
      closeModal('modal-button');
      loadButtons();
    } catch (e) { alert(e.message); }
  });

  // Schedule form
  document.getElementById('btn-confirm-schedule').addEventListener('click', async () => {
    const label    = document.getElementById('schedule-name').value.trim();
    const buttonId = document.getElementById('schedule-button').value;
    const cron     = document.getElementById('schedule-cron').value.trim();
    if (!label || !buttonId || !cron) return alert('请填写完整信息');
    try {
      await post('/schedules', {
        remote_id: currentRemoteId,
        button_id: Number(buttonId),
        cron_expr: cron,
        label,
      });
      closeModal('modal-schedule');
      loadSchedules();
    } catch (e) { alert(e.message); }
  });

  // Generic close buttons (data-close attribute)
  document.querySelectorAll('[data-close]').forEach(btn => {
    btn.addEventListener('click', () => closeModal(btn.dataset.close));
  });

  // Click overlay backdrop to close
  document.querySelectorAll('.modal-overlay').forEach(overlay => {
    overlay.addEventListener('click', e => {
      if (e.target === overlay) overlay.hidden = true;
    });
  });
}

async function openPresets() {
  const presets = await get('/presets');
  const ul = document.getElementById('preset-list');
  ul.innerHTML = '';
  presets.forEach(p => {
    const li = document.createElement('li');
    li.innerHTML = `<div class="preset-name">${p.name}</div>
      <div class="preset-desc">${p.description || ''}</div>`;
    li.addEventListener('click', async () => {
      try {
        const data = await post('/presets/' + p.file + '/load');
        closeModal('modal-preset');
        await loadRemotes();
        selectRemote({ id: data.id, name: data.name, description: p.description });
      } catch (e) { alert(e.message); }
    });
    ul.appendChild(li);
  });
  showModal('modal-preset');
}

/* ── Import / Export ─────────────────────────────────────────────────────── */

function bindImportExport() {
  document.getElementById('btn-export').addEventListener('click', async () => {
    if (!currentRemoteId) return;
    const data = await get('/remotes/' + currentRemoteId + '/export');
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const a    = document.createElement('a');
    a.href     = URL.createObjectURL(blob);
    a.download = (data.name || 'remote') + '.json';
    a.click();
  });

  document.getElementById('btn-import').addEventListener('click', () =>
    document.getElementById('import-file-input').click());

  document.getElementById('import-file-input').addEventListener('change', async e => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      const result = await post('/remotes/import', data);
      await loadRemotes();
      selectRemote({ id: result.id, name: result.name, description: data.description || '' });
    } catch (e) { alert('导入失败: ' + e.message); }
    e.target.value = '';
  });
}

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function showModal(id)  { document.getElementById(id).hidden = false; }
function closeModal(id) { document.getElementById(id).hidden = true; }
