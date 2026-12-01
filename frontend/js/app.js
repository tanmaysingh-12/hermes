const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const CAT_ORDER = ['bills','food','eating out','transport','entertainment','health','other'];
const CAT_COLORS = ['var(--c0)','var(--c1)','var(--c2)','var(--c3)','var(--c4)','var(--c5)','var(--c6)'];

let now = new Date();
let curYear = now.getFullYear();
let curMonth = now.getMonth();
let splitPeople = [];
let currencySymbol = '$';
let currentUser = null;

// ---------------------------------------------------------------
// Toasts
// ---------------------------------------------------------------
function toast(message, isError = false) {
  const host = document.getElementById('toastHost');
  const el = document.createElement('div');
  el.className = 'toast' + (isError ? ' error' : '');
  el.textContent = message;
  host.appendChild(el);
  setTimeout(() => el.remove(), 4500);
}

// ---------------------------------------------------------------
// Auth screen wiring
// ---------------------------------------------------------------
function showAuthError(message) {
  const el = document.getElementById('authError');
  el.textContent = message;
  el.classList.remove('hidden');
}
function hideAuthError() {
  document.getElementById('authError').classList.add('hidden');
}

document.getElementById('toRegister').addEventListener('click', () => {
  hideAuthError();
  document.getElementById('loginForm').classList.add('hidden');
  document.getElementById('registerForm').classList.remove('hidden');
  document.getElementById('toRegisterWrap').classList.add('hidden');
  document.getElementById('toLoginWrap').classList.remove('hidden');
});
document.getElementById('toLogin').addEventListener('click', () => {
  hideAuthError();
  document.getElementById('registerForm').classList.add('hidden');
  document.getElementById('loginForm').classList.remove('hidden');
  document.getElementById('toLoginWrap').classList.add('hidden');
  document.getElementById('toRegisterWrap').classList.remove('hidden');
});

document.getElementById('loginForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  hideAuthError();
  const email = document.getElementById('loginEmail').value.trim();
  const password = document.getElementById('loginPassword').value;
  try {
    const { user } = await Api.login(email, password);
    await enterApp(user);
  } catch (err) {
    showAuthError(err.message);
  }
});

document.getElementById('registerForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  hideAuthError();
  const email = document.getElementById('registerEmail').value.trim();
  const password = document.getElementById('registerPassword').value;
  try {
    const { user } = await Api.register(email, password);
    await enterApp(user);
  } catch (err) {
    showAuthError(err.message);
  }
});

document.getElementById('logoutBtn').addEventListener('click', async () => {
  try {
    await Api.logout(); // revokes the session on the server and clears the cookie
  } catch (err) {
    // already logged out or expired: nothing to revoke
  }
  location.reload();
});

window.onAuthExpired = () => {
  toast('Your session expired. Please log in again.', true);
  setTimeout(() => location.reload(), 1200);
};

async function enterApp(user) {
  currentUser = user;
  currencySymbol = user.currency || '$';
  document.getElementById('userEmail').textContent = user.email;
  document.getElementById('currencySelect').value = currencySymbol;
  document.getElementById('authScreen').classList.add('hidden');
  document.getElementById('appScreen').classList.remove('hidden');
  document.getElementById('recStartDate').value = new Date().toISOString().slice(0, 10);
  await refresh();
}

(async function boot() {
  // Sessions now live in an HttpOnly cookie; drop the old localStorage token.
  try { localStorage.removeItem('hermes_token'); } catch (e) { /* storage blocked */ }
  try {
    const user = await Api.me();
    await enterApp(user);
  } catch (err) {
    // not logged in (or session expired): stay on the auth screen
  }
})();

// ---------------------------------------------------------------
// Month nav / currency
// ---------------------------------------------------------------
function changeMonth(dir) {
  curMonth += dir;
  if (curMonth > 11) { curMonth = 0; curYear++; }
  if (curMonth < 0) { curMonth = 11; curYear--; }
  refresh();
}

async function setCurrency(symbol) {
  currencySymbol = symbol;
  try {
    await Api.updateMe({ currency: symbol });
  } catch (err) {
    toast(err.message, true);
  }
  refresh();
}

function fmt(n) {
  return currencySymbol + Math.abs(n).toFixed(2);
}

// ---------------------------------------------------------------
// Transactions: add / delete
// ---------------------------------------------------------------
async function addIncome() {
  const desc = document.getElementById('incomeDesc').value.trim();
  const amt = parseFloat(document.getElementById('incomeAmount').value);
  if (!desc || isNaN(amt) || amt <= 0) return toast('Enter a description and a valid amount.', true);
  try {
    await Api.createTransaction({ type: 'income', name: desc, amount: amt, date: todayInSelectedMonth() });
    document.getElementById('incomeDesc').value = '';
    document.getElementById('incomeAmount').value = '';
    await refresh();
  } catch (err) {
    toast(err.message, true);
  }
}

async function addExpense() {
  const name = document.getElementById('expenseName').value.trim();
  const cat = document.getElementById('expenseCat').value;
  const amt = parseFloat(document.getElementById('expenseAmount').value);
  if (!name || isNaN(amt) || amt <= 0) return toast('Enter a description and a valid amount.', true);
  try {
    await Api.createTransaction({ type: 'expense', name, category: cat, amount: amt, date: todayInSelectedMonth() });
    document.getElementById('expenseName').value = '';
    document.getElementById('expenseAmount').value = '';
    await refresh();
  } catch (err) {
    toast(err.message, true);
  }
}

async function deleteTransactionById(id) {
  try {
    await Api.deleteTransaction(id);
    await refresh();
  } catch (err) {
    toast(err.message, true);
  }
}

// If viewing the current month, new entries land on today's date.
// If browsing a past/future month, they land on the 1st of that month
// so they show up in the right place.
function todayInSelectedMonth() {
  const today = new Date();
  if (curYear === today.getFullYear() && curMonth === today.getMonth()) {
    return today.toISOString().slice(0, 10);
  }
  return `${curYear}-${String(curMonth + 1).padStart(2, '0')}-01`;
}

// ---------------------------------------------------------------
// Main refresh: pulls transactions + summary + trend + recurring
// ---------------------------------------------------------------
async function refresh() {
  document.getElementById('monthLabel').textContent = `${MONTHS[curMonth]} ${curYear}`;
  document.getElementById('txMonthName').textContent = MONTHS[curMonth];

  try {
    const [txs, summary, trendData, rules] = await Promise.all([
      Api.listTransactions(curYear, curMonth),
      Api.summary(curYear, curMonth),
      Api.trend(curYear, curMonth, 6),
      Api.listRecurring(),
    ]);

    renderBalance(summary);
    renderTxList(txs);
    renderCategoryChart(summary.by_category);
    renderTrendChart(trendData);
    renderHermesAlert(summary.balance);
    renderRecurringList(rules);
  } catch (err) {
    toast(err.message, true);
  }
}

function renderBalance(summary) {
  const balEl = document.getElementById('balanceDisplay');
  balEl.textContent = (summary.balance < 0 ? '-' : '') + fmt(summary.balance);
  balEl.className = 'balance-amount' + (summary.balance < 0 ? ' negative' : '');
  document.getElementById('totalIncome').textContent = fmt(summary.income);
  document.getElementById('totalSpent').textContent = fmt(summary.expense);

  const pct = summary.income > 0 ? Math.min((summary.expense / summary.income) * 100, 100) : 0;
  const prog = document.getElementById('spendProgress');
  prog.style.width = pct + '%';
  prog.className = 'progress-fill' + (summary.expense > summary.income ? ' over' : '');
}

function renderTxList(txs) {
  const txList = document.getElementById('txList');
  if (!txs.length) {
    txList.innerHTML = '<div class="empty">No transactions this month</div>';
    return;
  }
  txList.innerHTML = txs.map((t) => {
    const tag = t.type === 'income' ? 'income' : (t.category || 'other');
    const recurringBadge = t.recurring_rule_id ? ' ↻' : '';
    return `<div class="tx-item">
      <span class="tx-tag">${escapeHtml(tag)}</span>
      <span class="tx-name">${escapeHtml(t.name)}${recurringBadge}</span>
      <span style="color:var(--muted);font-size:0.7rem">${t.date}</span>
      <span class="tx-amount ${t.type === 'income' ? 'income' : ''}">
        ${t.type === 'income' ? '+' : '-'}${fmt(t.amount)}
      </span>
      <button class="danger" data-action="delete-transaction" data-id="${t.id}">DEL</button>
    </div>`;
  }).join('');
}

function renderCategoryChart(byCategory) {
  const catEl = document.getElementById('catChart');
  const cats = CAT_ORDER.filter((c) => byCategory[c]);
  if (!cats.length) {
    catEl.innerHTML = '<div class="empty">No expenses yet</div>';
    return;
  }
  const maxVal = Math.max(...Object.values(byCategory), 1);
  catEl.innerHTML = cats.map((c) => {
    const pct = (byCategory[c] / maxVal * 100).toFixed(1);
    const color = CAT_COLORS[CAT_ORDER.indexOf(c)];
    return `<div class="cat-row">
      <div class="cat-label"><span>${c}</span><b>${fmt(byCategory[c])}</b></div>
      <div class="cat-bar"><div class="cat-fill" style="width:${pct}%;background:${color}"></div></div>
    </div>`;
  }).join('');
}

function escapeHtml(s) {
  const div = document.createElement('div');
  div.textContent = s;
  return div.innerHTML;
}

// ---------------------------------------------------------------
// Trend chart (canvas) — same hand-drawn line chart as the original
// prototype, now fed by the /api/transactions/trend endpoint.
// ---------------------------------------------------------------
let lastTrendData = null;

function renderTrendChart(trendData) {
  lastTrendData = trendData;
  const canvas = document.getElementById('trendChart');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const rect = canvas.parentElement.getBoundingClientRect();
  if (!rect.width || !rect.height) return;

  const labels = trendData.labels.map((l) => {
    const [y, m] = l.split('-');
    return MONTHS[parseInt(m, 10) - 1].slice(0, 3);
  });
  const incomeData = trendData.income;
  const spendData = trendData.expense;
  const balanceData = trendData.balance;

  const dpr = window.devicePixelRatio || 1;
  canvas.width = rect.width * dpr;
  canvas.height = rect.height * dpr;
  canvas.style.width = rect.width + 'px';
  canvas.style.height = rect.height + 'px';
  ctx.scale(dpr, dpr);

  const W = rect.width;
  const H = rect.height;
  const PAD = { top: 16, right: 20, bottom: 32, left: 56 };
  const chartW = W - PAD.left - PAD.right;
  const chartH = H - PAD.top - PAD.bottom;

  ctx.clearRect(0, 0, W, H);

  const allVals = [...incomeData, ...spendData, ...balanceData];
  const minVal = Math.min(...allVals, 0);
  const maxVal = Math.max(...allVals, 1);
  const range = maxVal - minVal || 1;

  const toX = (i) => PAD.left + (i / (labels.length - 1 || 1)) * chartW;
  const toY = (v) => PAD.top + chartH - ((v - minVal) / range) * chartH;

  ctx.strokeStyle = '#2e2e2e';
  ctx.lineWidth = 1;
  for (let g = 0; g <= 4; g++) {
    const y = PAD.top + (g / 4) * chartH;
    ctx.beginPath();
    ctx.moveTo(PAD.left, y);
    ctx.lineTo(PAD.left + chartW, y);
    ctx.stroke();
    const val = maxVal - (g / 4) * range;
    ctx.fillStyle = '#555';
    ctx.font = `10px 'DM Mono', monospace`;
    ctx.textAlign = 'right';
    ctx.fillText(currencySymbol + Math.round(val), PAD.left - 6, y + 4);
  }

  if (minVal < 0) {
    const zy = toY(0);
    ctx.strokeStyle = '#444';
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(PAD.left, zy);
    ctx.lineTo(PAD.left + chartW, zy);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  function drawLine(data, color, fillColor) {
    if (data.every((v) => v === 0)) return;

    ctx.beginPath();
    ctx.moveTo(toX(0), toY(data[0]));
    for (let i = 1; i < data.length; i++) {
      const xMid = (toX(i - 1) + toX(i)) / 2;
      const yMid = (toY(data[i - 1]) + toY(data[i])) / 2;
      ctx.quadraticCurveTo(toX(i - 1), toY(data[i - 1]), xMid, yMid);
    }
    ctx.lineTo(toX(data.length - 1), toY(data[data.length - 1]));
    ctx.lineTo(toX(data.length - 1), toY(0));
    ctx.lineTo(toX(0), toY(0));
    ctx.closePath();
    const grad = ctx.createLinearGradient(0, PAD.top, 0, PAD.top + chartH);
    grad.addColorStop(0, fillColor);
    grad.addColorStop(1, 'transparent');
    ctx.fillStyle = grad;
    ctx.fill();

    ctx.beginPath();
    ctx.moveTo(toX(0), toY(data[0]));
    for (let i = 1; i < data.length; i++) {
      const xMid = (toX(i - 1) + toX(i)) / 2;
      const yMid = (toY(data[i - 1]) + toY(data[i])) / 2;
      ctx.quadraticCurveTo(toX(i - 1), toY(data[i - 1]), xMid, yMid);
    }
    ctx.lineTo(toX(data.length - 1), toY(data[data.length - 1]));
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.5;
    ctx.lineJoin = 'round';
    ctx.stroke();

    data.forEach((v, i) => {
      ctx.beginPath();
      ctx.arc(toX(i), toY(v), 4, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = '#0e0e0e';
      ctx.lineWidth = 2;
      ctx.stroke();
    });
  }

  drawLine(balanceData, '#5cd0ff', 'rgba(92,208,255,0.08)');
  drawLine(spendData, '#ff5c5c', 'rgba(255,92,92,0.08)');
  drawLine(incomeData, '#b87333', 'rgba(184,115,51,0.12)');

  ctx.fillStyle = '#555';
  ctx.font = `10px 'DM Mono', monospace`;
  ctx.textAlign = 'center';
  labels.forEach((l, i) => {
    ctx.fillStyle = i === labels.length - 1 ? '#b87333' : '#555';
    ctx.fillText(l, toX(i), H - 8);
  });

  document.getElementById('trendLabel').textContent = `Last ${labels.length} Months`;
}

window.addEventListener('resize', () => { if (lastTrendData) renderTrendChart(lastTrendData); });

// ---------------------------------------------------------------
// Hermes flavor alert (unchanged from the original prototype)
// ---------------------------------------------------------------
const SANDAL_SVG = `
<svg class="sandal-svg" viewBox="0 0 52 52" fill="none" xmlns="http://www.w3.org/2000/svg">
  <ellipse cx="26" cy="38" rx="18" ry="6" fill="#6b3a1f" stroke="#b87333" stroke-width="1.5"/>
  <ellipse cx="26" cy="38" rx="14" ry="4" fill="#4a2810" opacity="0.6"/>
  <path d="M12 36 Q26 28 40 36" stroke="#b87333" stroke-width="2.5" fill="none" stroke-linecap="round"/>
  <path d="M18 38 L26 30 L34 38" stroke="#8a5520" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="26" cy="30" r="2.5" fill="#b87333" stroke="#e8a050" stroke-width="1"/>
  <g class="wing-left" style="transform-origin:16px 34px">
    <path d="M16 34 C8 28, 4 20, 8 14 C10 18, 12 24, 16 34Z" fill="#b87333" opacity="0.9"/>
    <path d="M16 34 C10 26, 7 18, 11 12 C12 16, 13 22, 16 34Z" fill="#e8a050" opacity="0.5"/>
  </g>
  <g class="wing-right" style="transform-origin:36px 34px">
    <path d="M36 34 C44 28, 48 20, 44 14 C42 18, 40 24, 36 34Z" fill="#b87333" opacity="0.9"/>
    <path d="M36 34 C42 26, 45 18, 41 12 C40 16, 39 22, 36 34Z" fill="#e8a050" opacity="0.5"/>
  </g>
</svg>`;

const LOW_TIPS = [
  "Even Hermes watched his coin purse. Cut eating out this week.",
  "The gods of Olympus budgeted too. Try a no-spend day tomorrow.",
  "Your wallet is lighter than Hermes' sandals. Pause non-essentials.",
  "Mercury advises: cancel one subscription you forgot about.",
  "Low funds detected. Cook at home — feasts are for payday.",
];

const HIGH_MSGS = [
  "Hermes smiles upon your treasury. Wealth flows through discipline!",
  "Over 1,000 saved — your coffers overflow. Consider investing the surplus.",
  "The messenger god applauds your financial speed. Keep this momentum!",
  "You've outpaced the average mortal. Hermes tips his winged hat to you.",
  "A fortune worthy of Olympus. Well done — now protect it wisely.",
];

function renderHermesAlert(balance) {
  const el = document.getElementById('hermesAlert');
  if (balance <= 100 && balance >= 0) {
    const tip = LOW_TIPS[Math.floor(Math.random() * LOW_TIPS.length)];
    el.style.display = 'block';
    el.innerHTML = `<div class="hermes-alert warning">
      <div class="sandal-wrap">${SANDAL_SVG}</div>
      <div class="hermes-alert-text">
        <div class="hermes-alert-title">⚠️ Hermes Warns You</div>
        <div class="hermes-alert-msg">${tip}</div>
      </div>
    </div>`;
  } else if (balance > 1000) {
    const msg = HIGH_MSGS[Math.floor(Math.random() * HIGH_MSGS.length)];
    el.style.display = 'block';
    el.innerHTML = `<div class="hermes-alert success">
      <div class="sandal-wrap">${SANDAL_SVG}</div>
      <div class="hermes-alert-text">
        <div class="hermes-alert-title">🏆 Hermes Congratulates You</div>
        <div class="hermes-alert-msg">${msg}</div>
      </div>
    </div>`;
  } else {
    el.style.display = 'none';
    el.innerHTML = '';
  }
}

// ---------------------------------------------------------------
// Recurring transactions
// ---------------------------------------------------------------
function renderRecurringList(rules) {
  const el = document.getElementById('recurringList');
  if (!rules.length) {
    el.innerHTML = '<div class="empty">No recurring transactions set up</div>';
    return;
  }
  el.innerHTML = rules.map((r) => `
    <div class="recurring-item">
      <span class="toggle-chip ${r.active ? 'on' : ''}" data-action="toggle-recurring" data-id="${r.id}" data-active="${!r.active}">
        ${r.active ? 'ACTIVE' : 'PAUSED'}
      </span>
      <span class="rname">${escapeHtml(r.name)}</span>
      <span class="rmeta">${r.frequency} · next ${r.next_due_date}${r.category ? ' · ' + escapeHtml(r.category) : ''}</span>
      <span class="ramount ${r.type}">${r.type === 'income' ? '+' : '-'}${fmt(r.amount)}</span>
      <button class="danger" data-action="delete-recurring" data-id="${r.id}">DEL</button>
    </div>
  `).join('');
}

async function addRecurring() {
  const name = document.getElementById('recName').value.trim();
  const type = document.getElementById('recType').value;
  const category = document.getElementById('recCategory').value;
  const frequency = document.getElementById('recFrequency').value;
  const amount = parseFloat(document.getElementById('recAmount').value);
  const start_date = document.getElementById('recStartDate').value;
  const end_date = document.getElementById('recEndDate').value || null;

  if (!name || isNaN(amount) || amount <= 0) return toast('Enter a name and a valid amount.', true);
  if (!start_date) return toast('Pick a start date.', true);

  try {
    await Api.createRecurring({ name, type, category, frequency, amount, start_date, end_date });
    document.getElementById('recName').value = '';
    document.getElementById('recAmount').value = '';
    document.getElementById('recEndDate').value = '';
    toast(`"${name}" recurring rule added.`);
    await refresh();
  } catch (err) {
    toast(err.message, true);
  }
}

async function toggleRecurring(id, active) {
  try {
    await Api.updateRecurring(id, { active });
    await refresh();
  } catch (err) {
    toast(err.message, true);
  }
}

async function deleteRecurringById(id) {
  try {
    await Api.deleteRecurring(id);
    await refresh();
  } catch (err) {
    toast(err.message, true);
  }
}

// ---------------------------------------------------------------
// CSV import
// ---------------------------------------------------------------
document.getElementById('csvFileInput').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const resultEl = document.getElementById('importResult');
  resultEl.classList.remove('hidden');
  resultEl.innerHTML = 'Importing…';
  try {
    const result = await Api.importCsv(file);
    let html = `Imported ${result.created} transaction${result.created === 1 ? '' : 's'}.`;
    if (result.errors && result.errors.length) {
      html += `<div class="errs">${result.errors.map(escapeHtml).join('<br>')}</div>`;
    }
    resultEl.innerHTML = html;
    await refresh();
  } catch (err) {
    resultEl.innerHTML = `<span class="errs">${escapeHtml(err.message)}</span>`;
  } finally {
    e.target.value = '';
  }
});

// ---------------------------------------------------------------
// Split bill (client-side calculator; optionally posts a real expense)
// ---------------------------------------------------------------
function addPerson() {
  const name = document.getElementById('personName').value.trim();
  if (!name) return;
  splitPeople.push(name);
  document.getElementById('personName').value = '';
  renderPeople();
}

function removePerson(i) {
  splitPeople.splice(i, 1);
  renderPeople();
}

function renderPeople() {
  const el = document.getElementById('splitPeople');
  if (!splitPeople.length) { el.innerHTML = ''; return; }
  el.innerHTML = splitPeople.map((p, i) =>
    `<div class="person-chip">${escapeHtml(p)}<button data-action="remove-person" data-index="${i}">✕</button></div>`
  ).join('');
}

async function calculateSplit() {
  const desc = document.getElementById('splitDesc').value.trim();
  const total = parseFloat(document.getElementById('splitTotal').value);
  if (!desc || isNaN(total) || total <= 0) return toast('Enter a bill description and amount.', true);
  if (splitPeople.length === 0) return toast('Add at least one person to split with.', true);

  const allPeople = ['You', ...splitPeople];
  const each = total / allPeople.length;
  const res = document.getElementById('splitResult');
  res.innerHTML = `<div class="split-result">
    <h3>${escapeHtml(desc)} — Total: ${fmt(total)}</h3>
    ${allPeople.map((p) => `<div class="split-item"><span>${escapeHtml(p)}</span><span style="color:var(--accent)">${fmt(each)}</span></div>`).join('')}
  </div>`;

  if (confirm(`Add your share (${fmt(each)}) as a "Bills" expense?`)) {
    try {
      await Api.createTransaction({
        type: 'expense',
        name: `Split: ${desc}`,
        category: 'bills',
        amount: each,
        date: todayInSelectedMonth(),
        is_split: true,
        split_people: splitPeople,
      });
      await refresh();
    } catch (err) {
      toast(err.message, true);
    }
  }
}

// ---------------------------------------------------------------
// Enter-key shortcuts
// ---------------------------------------------------------------
// ---------------------------------------------------------------
// Event wiring. No inline event-handler attributes: the Content-Security-Policy
// only lets scripts from js/*.js run, which also blocks injected handlers.
// ---------------------------------------------------------------
const on = (id, event, handler) => document.getElementById(id).addEventListener(event, handler);
on('prevMonthBtn', 'click', () => changeMonth(-1));
on('nextMonthBtn', 'click', () => changeMonth(1));
on('currencySelect', 'change', (e) => setCurrency(e.target.value));
on('addIncomeBtn', 'click', () => addIncome());
on('addExpenseBtn', 'click', () => addExpense());
on('addRecurringBtn', 'click', () => addRecurring());
on('exportCsvBtn', 'click', () => Api.exportCsv().catch((err) => toast(err.message, true)));
on('addPersonBtn', 'click', () => addPerson());
on('calculateSplitBtn', 'click', () => calculateSplit());

// Buttons inside rendered lists carry data-action attributes.
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-action]');
  if (!el) return;
  const id = Number(el.dataset.id);
  switch (el.dataset.action) {
    case 'delete-transaction': deleteTransactionById(id); break;
    case 'toggle-recurring': toggleRecurring(id, el.dataset.active === 'true'); break;
    case 'delete-recurring': deleteRecurringById(id); break;
    case 'remove-person': removePerson(Number(el.dataset.index)); break;
  }
});

document.getElementById('incomeAmount').addEventListener('keydown', (e) => e.key === 'Enter' && addIncome());
document.getElementById('expenseAmount').addEventListener('keydown', (e) => e.key === 'Enter' && addExpense());
document.getElementById('personName').addEventListener('keydown', (e) => e.key === 'Enter' && addPerson());
