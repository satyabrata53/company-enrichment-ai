/* ============================================================
   DOM REFERENCES
   ============================================================ */
const companyUrlInput   = document.getElementById('companyUrl');
const websiteNameInput  = document.getElementById('websiteName');
const enrichButton      = document.getElementById('enrichButton');
const loadResultsButton = document.getElementById('loadResults');
const spinner           = document.getElementById('spinner');
const progressSteps     = document.getElementById('progressSteps');
const statusText        = document.getElementById('statusText');
const results           = document.getElementById('results');
const resultsWrapper    = document.getElementById('resultsWrapper');
const resultsCount      = document.getElementById('resultsCount');
const toastContainer    = document.getElementById('toast-container');

const steps = [
  document.getElementById('step1'),
  document.getElementById('step2'),
  document.getElementById('step3'),
  document.getElementById('step4'),
];

/* ============================================================
   PROGRESS STEP MANAGEMENT
   ============================================================ */
let stepTimer = null;

function activateStep(index) {
  steps.forEach((s, i) => {
    s.classList.remove('active', 'done');
    if (i < index)  s.classList.add('done');
    if (i === index) s.classList.add('active');
  });
}

function startProgress() {
  spinner.classList.remove('hidden');
  progressSteps.classList.remove('hidden');
  statusText.classList.add('hidden');
  activateStep(0);
  let i = 0;
  stepTimer = setInterval(() => {
    i++;
    if (i < steps.length - 1) activateStep(i);
    else clearInterval(stepTimer);
  }, 1800);
}

function finishProgress(success = true) {
  clearInterval(stepTimer);
  spinner.classList.add('hidden');
  if (success) {
    steps.forEach(s => { s.classList.remove('active'); s.classList.add('done'); });
    setTimeout(resetProgress, 2800);
  } else {
    resetProgress();
  }
}

function resetProgress() {
  progressSteps.classList.add('hidden');
  statusText.classList.remove('hidden');
  steps.forEach(s => s.classList.remove('active', 'done'));
}

/* ============================================================
   STATUS TEXT
   ============================================================ */
function setStatus(message, isError = false) {
  statusText.textContent = message;
  statusText.classList.toggle('error', isError);
}

function setLoading(loading) {
  enrichButton.disabled    = loading;
  loadResultsButton.disabled = loading;
  websiteNameInput.disabled = loading;
  companyUrlInput.disabled = loading;
}

/* ============================================================
   TOAST NOTIFICATIONS
   ============================================================ */
function showToast(message, type = 'success', durationMs = 3000) {
  const icons = { success: '✓', error: '✕', info: 'ℹ' };
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.textContent = `${icons[type] || ''} ${message}`;
  toastContainer.appendChild(toast);
  setTimeout(() => {
    toast.classList.add('toast-out');
    toast.addEventListener('animationend', () => toast.remove(), { once: true });
  }, durationMs);
}

/* ============================================================
   COPY TO CLIPBOARD
   ============================================================ */
function copyText(text, btn) {
  navigator.clipboard.writeText(text).then(() => {
    btn.textContent = '✓';
    btn.classList.add('copied');
    showToast('Outreach message copied!', 'success');
    setTimeout(() => { btn.textContent = '⎘'; btn.classList.remove('copied'); }, 2000);
  }).catch(() => showToast('Copy failed — please copy manually.', 'error'));
}

/* ============================================================
   FORMATTING HELPERS
   ============================================================ */
function safeText(value) {
  if (Array.isArray(value)) return value.length ? value.join(', ') : null;
  const s = (value || '').trim();
  return (s && s !== 'N/A') ? s : null;
}

function naSpan(text, cls = 'field-value') {
  const el = document.createElement('span');
  if (text) { el.className = cls; el.textContent = text; }
  else      { el.className = `${cls} na`; el.textContent = 'N/A'; }
  return el;
}

function formatTimestamp(ts) {
  if (!ts) return '';
  try {
    return new Date(ts + 'Z').toLocaleString(undefined, {
      month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
    });
  } catch { return ts; }
}

/* ============================================================
   CARD BUILDER
   ============================================================ */
function buildCard(company, delay = 0) {
  const card = document.createElement('article');
  card.className = 'result-card';
  card.style.animationDelay = `${delay}ms`;

  /* ---- HEADER ---- */
  const header = document.createElement('div');
  header.className = 'card-header';

  const info = document.createElement('div');
  info.className = 'card-company-info';

  const nameEl = document.createElement('div');
  nameEl.className = 'card-company-name';
  nameEl.textContent = safeText(company.company_name) || safeText(company.website_name) || 'Unknown Company';

  const badge = document.createElement('span');
  badge.className = 'card-website-badge';
  badge.textContent = safeText(company.website_name) || '--';

  info.append(nameEl, badge);

  const ts = document.createElement('span');
  ts.className = 'card-timestamp';
  ts.textContent = formatTimestamp(company.created_at);

  header.append(info, ts);

  /* ---- BODY ---- */
  const body = document.createElement('div');
  body.className = 'card-body';

  /* -- Contact section -- */
  const contactSection = document.createElement('div');
  contactSection.className = 'contact-section';

  const contactLabel = document.createElement('div');
  contactLabel.className = 'card-section-label';
  contactLabel.textContent = 'Contact Info';
  contactSection.appendChild(contactLabel);

  // Address
  const addrField = makeField('Address', safeText(company.address));
  contactSection.appendChild(addrField);

  // Phone
  const phoneField = makeChipField('Phone', safeText(company.mobile_number)
    ? [{ text: company.mobile_number, cls: 'phone-chip' }] : null);
  contactSection.appendChild(phoneField);

  // Email
  const emails = Array.isArray(company.mail) ? company.mail : (company.mail ? [company.mail] : []);
  const emailField = makeChipField('Email', emails.length
    ? emails.map(e => ({ text: e, cls: 'email-chip' })) : null);
  contactSection.appendChild(emailField);

  /* -- AI Insights section -- */
  const insightsSection = document.createElement('div');
  insightsSection.className = 'insights-section';

  const insightsLabel = document.createElement('div');
  insightsLabel.className = 'card-section-label';
  insightsLabel.textContent = 'AI Insights';
  insightsSection.appendChild(insightsLabel);

  insightsSection.appendChild(makeInsightField('Core Service', company.core_service));
  insightsSection.appendChild(makeInsightField('Target Customer', company.target_customer));
  insightsSection.appendChild(makeInsightField('Pain Point', company.probable_pain_point));

  /* -- Outreach opener -- */
  const outreachBox = document.createElement('div');
  outreachBox.className = 'outreach-box';

  const outreachLabel = document.createElement('div');
  outreachLabel.className = 'card-section-label';
  outreachLabel.textContent = 'Outreach Opener';

  const outreachText = document.createElement('p');
  const openerVal = safeText(company.outreach_opener);
  outreachText.className = openerVal ? 'outreach-text' : 'outreach-text na';
  outreachText.textContent = openerVal || 'N/A';

  const copyBtn = document.createElement('button');
  copyBtn.className = 'copy-btn';
  copyBtn.title = 'Copy to clipboard';
  copyBtn.setAttribute('aria-label', 'Copy outreach message');
  copyBtn.textContent = '⎘';
  if (openerVal) copyBtn.addEventListener('click', () => copyText(openerVal, copyBtn));
  else           copyBtn.disabled = true;

  outreachBox.append(outreachLabel, outreachText, copyBtn);

  body.append(contactSection, insightsSection, outreachBox);
  card.append(header, body);
  return card;
}

function makeField(label, value) {
  const wrap = document.createElement('div');
  wrap.className = 'field';
  wrap.style.marginBottom = '8px';

  const lbl = document.createElement('span');
  lbl.className = 'field-label';
  lbl.textContent = label;

  wrap.append(lbl, naSpan(value));
  return wrap;
}

function makeChipField(label, chips) {
  const wrap = document.createElement('div');
  wrap.className = 'field';
  wrap.style.marginBottom = '8px';

  const lbl = document.createElement('span');
  lbl.className = 'field-label';
  lbl.textContent = label;
  wrap.appendChild(lbl);

  if (chips && chips.length) {
    const list = document.createElement('div');
    list.className = 'chip-list';
    chips.forEach(({ text, cls }) => {
      const chip = document.createElement('span');
      chip.className = `chip ${cls}`;
      chip.textContent = text;
      list.appendChild(chip);
    });
    wrap.appendChild(list);
  } else {
    wrap.appendChild(naSpan(null));
  }
  return wrap;
}

function makeInsightField(label, value) {
  const wrap = document.createElement('div');
  wrap.className = 'insight-field';

  const lbl = document.createElement('span');
  lbl.className = 'insight-label';
  lbl.textContent = label;

  wrap.append(lbl, naSpan(safeText(value), 'insight-value'));
  return wrap;
}

/* ============================================================
   RENDER COMPANIES
   ============================================================ */
function renderCompanies(companies) {
  results.innerHTML = '';

  if (!companies.length) {
    const empty = document.createElement('div');
    empty.className = 'empty-state';
    empty.innerHTML = `
      <div class="empty-icon" aria-hidden="true"></div>
      <p>No results yet. Enter a company URL above and click <strong>Analyze</strong>.</p>
      <span class="empty-hint">Supports any publicly accessible website.</span>`;
    results.appendChild(empty);
    resultsWrapper.classList.remove('hidden');
    resultsCount.textContent = '';
    return;
  }

  const fragment = document.createDocumentFragment();
  companies.forEach((company, i) => fragment.appendChild(buildCard(company, i * 60)));
  results.appendChild(fragment);

  resultsWrapper.classList.remove('hidden');
  resultsCount.textContent = `${companies.length} ${companies.length === 1 ? 'result' : 'results'}`;
}

/* ============================================================
   ENRICH
   ============================================================ */
async function enrichCompany() {
  const url = companyUrlInput.value.trim();
  const websiteName = websiteNameInput.value.trim();
  if (!url) {
    showToast('Please enter a company URL first.', 'error');
    companyUrlInput.focus();
    return;
  }

  setLoading(true);
  startProgress();
  setStatus('Analyzing…');

  try {
    const response = await fetch('/enrich', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, website_name: websiteName }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Enrichment failed.');

    finishProgress(true);
    renderCompanies([data]);
    setStatus('Enrichment complete.');
    showToast('Company enriched successfully!', 'success');
  } catch (err) {
    finishProgress(false);
    setStatus(err.message, true);
    showToast(err.message, 'error', 4000);
  } finally {
    setLoading(false);
  }
}

/* ============================================================
   LOAD ALL RESULTS
   ============================================================ */
async function loadResults() {
  setLoading(true);
  setStatus('Loading saved results…');

  try {
    const response = await fetch('/results');
    const data = await response.json();
    if (!response.ok) throw new Error('Could not load saved results.');

    renderCompanies(data);
    setStatus(`Showing ${data.length} saved result${data.length === 1 ? '' : 's'}.`);
  } catch (err) {
    setStatus(err.message, true);
    showToast(err.message, 'error', 4000);
  } finally {
    setLoading(false);
  }
}

/* ============================================================
   EVENT LISTENERS
   ============================================================ */
enrichButton.addEventListener('click', enrichCompany);
loadResultsButton.addEventListener('click', loadResults);

// Enter key submits
companyUrlInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') enrichCompany();
});

websiteNameInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') enrichCompany();
});
