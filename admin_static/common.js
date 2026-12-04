/* ==========================================================================
   杏林后台 · 公共脚本
   侧边栏注入 / token 校验 / api 封装 / toast / 统一确认弹窗 / 修改密码 / 登出
   ========================================================================== */
const ADMIN_TOKEN_KEY = 'admin_token';
const ADMIN_USER_KEY = 'admin_username';

/* ---- 管理端布局样式（随侧边栏注入，仅管理端加载） ---- */
const LAYOUT_CSS = `
.layout { display: flex; min-height: 100vh; }
.sidebar { width: 212px; background: var(--primary); color: #fff; display: flex; flex-direction: column; flex-shrink: 0; }
.sidebar-brand { display: flex; align-items: center; gap: 10px; padding: 20px 18px 16px; }
.sidebar-brand .seal { width: 38px; height: 38px; font-size: 21px; border-radius: 10px; }
.sidebar-brand .brand-text { font-family: var(--font-title); font-size: 17px; letter-spacing: 1px; }
.sidebar nav { flex: 1; padding: 6px 12px; display: flex; flex-direction: column; gap: 2px; }
.sidebar nav a { display: flex; align-items: center; justify-content: space-between; color: #d5e0da; text-decoration: none; padding: 10px 14px; border-radius: 10px; font-size: 14px; }
.sidebar nav a:hover { background: rgba(255,255,255,.08); color: #fff; }
.sidebar nav a.active { background: rgba(255,255,255,.18); color: #fff; }
.sidebar nav .badge { background: var(--accent); color: #fff; border-radius: 999px; padding: 0 9px; font-size: 12px; line-height: 1.7; }
.sidebar-foot { padding: 14px 18px 18px; border-top: 1px solid rgba(255,255,255,.12); font-size: 13px; color: #c4d2ca; }
.sidebar-foot .admin-name { color: #fff; margin-bottom: 6px; }
.sidebar-foot a { color: #c4d2ca; cursor: pointer; text-decoration: none; }
.sidebar-foot a:hover { color: #fff; }
.main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
.topbar { background: var(--card); border-bottom: 1px solid var(--border); padding: 14px 28px; display: flex; justify-content: space-between; align-items: center; }
.topbar h1 { font-size: 19px; }
.topbar .date { color: var(--text-muted); font-size: 13px; }
.content { padding: 24px 28px; }
`;

/* ---- 基础工具 ---- */
function requireAuth() {
  if (!localStorage.getItem(ADMIN_TOKEN_KEY)) { location.href = '/admin-ui/login.html'; }
}

function api(path, opts = {}) {
  const token = localStorage.getItem(ADMIN_TOKEN_KEY);
  return fetch(path, {
    headers: { 'Authorization': 'Bearer ' + token, ...(opts.headers || {}) },
    ...opts
  }).then(resp => {
    if (resp.status === 401) { location.href = '/admin-ui/login.html'; throw new Error('未登录'); }
    return resp;
  });
}

function formatNumber(n) { return (n ?? 0).toLocaleString('zh-CN'); }

function todayString() {
  const d = new Date();
  const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()];
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 星期${week}`;
}

/* ---- toast 轻提示 ---- */
function toast(msg, type = 'ok') {
  let wrap = document.getElementById('toast-wrap');
  if (!wrap) {
    wrap = document.createElement('div');
    wrap.id = 'toast-wrap';
    wrap.className = 'toast-wrap';
    document.body.appendChild(wrap);
  }
  const t = document.createElement('div');
  t.className = 'toast' + (type === 'error' ? ' error' : '');
  t.textContent = msg;
  wrap.appendChild(t);
  setTimeout(() => t.remove(), 2600);
}

/* ---- 统一确认弹窗（替代原生 confirm） ---- */
function confirmDialog(title, msg, onOk, okText = '确认', danger = false) {
  let mask = document.getElementById('confirm-mask');
  if (!mask) {
    mask = document.createElement('div');
    mask.id = 'confirm-mask';
    mask.className = 'modal-mask';
    mask.innerHTML = `
      <div class="modal" style="max-width:400px">
        <div class="modal-head" id="confirm-title"></div>
        <div class="modal-body" id="confirm-msg" style="color:var(--text)"></div>
        <div class="modal-foot">
          <button class="btn btn-ghost" id="confirm-cancel">取消</button>
          <button class="btn" id="confirm-ok"></button>
        </div>
      </div>`;
    document.body.appendChild(mask);
    document.getElementById('confirm-cancel').onclick = () => mask.classList.remove('show');
  }
  document.getElementById('confirm-title').textContent = title;
  document.getElementById('confirm-msg').textContent = msg;
  const okBtn = document.getElementById('confirm-ok');
  okBtn.textContent = okText;
  okBtn.className = 'btn' + (danger ? ' btn-danger' : '');
  mask.classList.add('show');
  okBtn.onclick = () => { mask.classList.remove('show'); onOk(); };
}

/* ---- 修改密码弹窗 ---- */
function openChangePassword() {
  let mask = document.getElementById('pw-mask');
  if (!mask) {
    mask = document.createElement('div');
    mask.id = 'pw-mask';
    mask.className = 'modal-mask';
    mask.innerHTML = `
      <div class="modal" style="max-width:400px">
        <div class="modal-head">修改密码</div>
        <div class="modal-body">
          <div class="field"><label>旧密码<span class="req">*</span></label><input id="pw-old" type="password"></div>
          <div class="field"><label>新密码<span class="req">*</span></label><input id="pw-new" type="password"></div>
          <div class="field"><label>确认新密码<span class="req">*</span></label><input id="pw-new2" type="password"></div>
          <div class="field err-hint" id="pw-err"></div>
        </div>
        <div class="modal-foot">
          <button class="btn btn-ghost" id="pw-cancel">取消</button>
          <button class="btn" id="pw-ok">确认修改</button>
        </div>
      </div>`;
    document.body.appendChild(mask);
    document.getElementById('pw-cancel').onclick = () => mask.classList.remove('show');
    document.getElementById('pw-ok').onclick = doChangePassword;
  }
  mask.classList.add('show');
}

async function doChangePassword() {
  const oldP = document.getElementById('pw-old').value;
  const newP = document.getElementById('pw-new').value;
  const newP2 = document.getElementById('pw-new2').value;
  const err = document.getElementById('pw-err');
  err.textContent = '';
  if (!oldP || !newP) { err.textContent = '请填写完整'; return; }
  if (newP !== newP2) { err.textContent = '两次新密码不一致'; return; }
  const btn = document.getElementById('pw-ok');
  btn.disabled = true;
  try {
    const resp = await api('/admin/change-password', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ old_password: oldP, new_password: newP })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { err.textContent = data.detail || '修改失败'; return; }
    toast('密码已修改，请重新登录');
    setTimeout(() => { localStorage.clear(); location.href = '/admin-ui/login.html'; }, 900);
  } catch (e) {
    err.textContent = '网络错误';
  } finally {
    btn.disabled = false;
  }
}

/* ---- 登出 ---- */
async function logout() {
  try { await api('/admin/logout', { method: 'POST' }); } catch (e) { /* 忽略 */ }
  localStorage.removeItem(ADMIN_TOKEN_KEY);
  localStorage.removeItem(ADMIN_USER_KEY);
  location.href = '/admin-ui/login.html';
}

/* ---- 侧边栏注入 ---- */
function injectSidebar(activeKey) {
  if (!document.getElementById('admin-layout-css')) {
    const style = document.createElement('style');
    style.id = 'admin-layout-css';
    style.textContent = LAYOUT_CSS;
    document.head.appendChild(style);
  }
  const username = localStorage.getItem(ADMIN_USER_KEY) || 'admin';
  const navItems = [
    { key: 'overview', label: '总览', href: 'index.html' },
    { key: 'conversations', label: '会话管理', href: 'conversations.html' },
    { key: 'graph', label: '知识图谱管理', href: 'graph.html' },
    { key: 'vector', label: '向量库管理', href: 'vector.html' },
    { key: 'unanswered', label: '未收录问题池', href: 'unanswered.html', badge: true },
    { key: 'testbench', label: '在线测试台', href: 'testbench.html' },
    { key: 'recycle', label: '回收站', href: 'recycle.html' },
    { key: 'logs', label: '操作日志', href: 'logs.html' },
  ];
  const navHtml = navItems.map(it => `
    <a href="${it.href}" class="${it.key === activeKey ? 'active' : ''}">
      <span>${it.label}</span>
      ${it.badge ? '<span class="badge" id="unanswered-badge" style="display:none"></span>' : ''}
    </a>`).join('');

  document.getElementById('sidebar').innerHTML = `
    <div class="sidebar-brand"><span class="seal">杏</span><span class="brand-text">杏林后台</span></div>
    <nav>${navHtml}</nav>
    <div class="sidebar-foot">
      <div class="admin-name">管理员 ${username}</div>
      <div><a onclick="openChangePassword()">修改密码</a> · <a onclick="logout()">退出登录</a></div>
    </div>`;
  loadUnansweredBadge();
}

async function loadUnansweredBadge() {
  try {
    const resp = await api('/admin/unanswered?status=pending&page_size=1');
    const d = await resp.json();
    const badge = document.getElementById('unanswered-badge');
    if (badge && d.total > 0) { badge.textContent = d.total; badge.style.display = ''; }
  } catch (e) { /* 忽略角标失败 */ }
}

/* ---- 共用中文映射（仅前端展示，接口请求仍传原英文键名） ---- */
const GRAPH_LABEL_CN = {
  Disease: '疾病',
  Symptom: '症状',
  Food: '食物',
  Drug: '药品',
  Check: '检查项目',
  Department: '科室',
  Producer: '生产厂商',
  SubHealthState: '亚健康状态',
  Supplement: '保健品',
  Contraindication: '禁忌人群',
};

const GRAPH_REL_CN = {
  has_symptom: '常见症状',
  acompany_with: '并发症',
  recommand_eat: '推荐饮食',
  do_eat: '宜吃食物',
  no_eat: '忌吃食物',
  recommand_drug: '常用药品',
  command_drug: '慎用/禁用药品',
  need_check: '需要检查',
  belongs_to: '所属科室',
  drugs_of: '生产厂商',
  suitable_for: '适用人群/状态',
  contraindicated_for: '禁忌人群/状态',
};

const GRAPH_PROP_CN = {
  name: '名称',
  desc: '描述',
  cause: '病因',
  prevent: '预防措施',
  cure_way: '调理/处理方式',
  cure_lasttime: '调理周期',
  cure_prob: '参考概率',
  easy_get: '易感人群',
  cure_department: '参考科室',
  evidence: '证据强度',
};

const INTENT_CN = {
  graph: '知识图谱',
  documents: '文献库',
  hybrid: '双路融合',
};

function labelCn(l) { return GRAPH_LABEL_CN[l] || l || ''; }
function relCn(r) { return GRAPH_REL_CN[r] || r || ''; }
function propCn(p) { return GRAPH_PROP_CN[p] || p || ''; }
function intentCn(i) { return INTENT_CN[i] || i || ''; }
