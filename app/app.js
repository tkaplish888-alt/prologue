// Shows the numbers in data.js. It works nothing out about the shop itself:
// site/build_app.py does the sums, and this file turns them into sentences.
{
const D = window.DATA;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const usd = n => '$' + Math.round(n).toLocaleString('en-US');
const day = s => new Date(s + 'T12:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
const list = a => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a.at(-1);

const NAMES = {
  google_search: 'Google ads', meta: 'Facebook and Instagram ads', email: 'Email newsletter',
  linkedin: 'LinkedIn ads', ai_agent: 'AI assistants like ChatGPT', direct: 'Unknown',
};
const PLAIN = { ...NAMES, email: 'the email newsletter' };          // for use inside a sentence
const SURE = { high: 'Very sure', medium: 'Fairly sure', low: 'Not very sure' };
const dot = id => `<span class="dot" style="--c:var(--${id})"></span>`;

// ---- Top of the page: ad money per day, week by week ----
{
  const { before, now, weekly } = D;
  const drop = (a, b) => Math.round(100 * (a - b) / a);
  const less = drop(before.spend, now.spend), sales = drop(before.sales, now.sales);
  const change = n => n === 0 ? 'the same' : `${Math.abs(n)}% ${n > 0 ? 'lower' : 'higher'}`;
  $('money-title').textContent = `Since it took over, ad spending is ${change(less)} and sales are ${change(sales)}`;
  $('figures').innerHTML =
    `<div><b>${usd(now.spend)}</b><span>on ads a day, was ${usd(before.spend)}</span></div>` +
    `<div><b>${Math.round(now.sales)}</b><span>sales a day, was ${Math.round(before.sales)}</span></div>`;

  const ids = ['linkedin', 'email', 'meta', 'google_search'];      // top of each bar to bottom
  const total = w => ids.reduce((sum, id) => sum + w.spend[id], 0);
  const max = Math.max(...weekly.map(total)) * 1.15;
  $('spend').innerHTML = weekly.map((w, i) => `<div class="bar" data-i="${i}">` + ids.filter(id => w.spend[id] > 0)
    .map(id => `<i style="--c:var(--${id});height:${100 * w.spend[id] / max}%"></i>`).join('') + '</div>').join('');
  const first = weekly.findIndex(w => w.week > D.start_run);
  $('spend').insertAdjacentHTML('beforeend', `<div class="start" style="left:${100 * first / weekly.length}%">Agent takes over</div>`);
  $('spend-key').innerHTML = [...ids].reverse().map(id => `<span>${dot(id)}${NAMES[id]}</span>`).join('');

  const rest = `Each bar is one week, ${day(weekly[0].week)} to ${day(D.updated)}. Its height is the ad money spent per day.`;
  $('spend-read').textContent = rest;
  const show = e => {
    const w = weekly[e.target.closest('.bar')?.dataset.i];
    if (w) $('spend-read').textContent = `Week of ${day(w.week)}: ${usd(total(w))} a day on ads, about ${Math.round(w.sales)} sales a day.`;
  };
  $('spend').addEventListener('pointerover', show);
  $('spend').addEventListener('click', show);
  $('spend').addEventListener('pointerleave', () => $('spend-read').textContent = rest);
}

// ---- Decisions ----
const did = m => m.to === 0 ? 'Stopped' : m.to < m.from ? 'Cut back' : m.from === 0 ? 'Restarted' : 'Spent more on';

function whyText({ channel, why: w, from, to }) {
  if (w.dry_days >= 7) return `They cost ${usd(w.dry_spend)} over ${w.dry_days} days, and no sales could be traced to them.`;
  if (!w.cost_recent) return 'Too few sales could be traced to it.';
  const base = w.cost_recent >= 1.1 * w.cost_before ? w.cost_before : w.cost_start;
  const verb = w.cost_recent > base ? 'risen' : 'fallen';
  return `The ad cost for each sale had ${verb} from about ${usd(base)} to ${usd(w.cost_recent)}.`;
}
function nextText({ to, after: a }) {
  if (!a) return 'Too early to say. The next weekly check will look at it.';
  const shop = `The whole shop made ${a.shop_sales[1]} sales that week, against ${a.shop_sales[0]} the week before.`;
  if (to === 0) return `The shop saved ${usd(a.spend[0] - a.spend[1])} in the first week. ${shop}`;
  if (!a.cost[0] || !a.cost[1]) return shop;
  return `A week later, the ad cost for each sale had gone from ${usd(a.cost[0])} to ${usd(a.cost[1])}. ${shop}`;
}
function showWeek(run) {
  for (const b of $('weeks').children) b.setAttribute('aria-pressed', b.dataset.run == run);
  const r = D.runs.find(r => r.run == run);
  $('week').innerHTML = r.moves.length ? r.moves.map(m => `
    <article class="move">
      <div><h4>${did(m)} ${PLAIN[m.channel]}</h4>
        <p class="amount">From ${usd(m.from)} a day to <b>${usd(m.to)} a day</b></p></div>
      <dl class="facts">
        <div><dt>Why</dt><dd>${whyText(m)}</dd></div>
        <div><dt>What happened next</dt><dd>${nextText(m)}</dd></div>
        <div><dt>How sure it was</dt><dd>${esc(SURE[m.sure] ?? m.sure)}</dd></div>
      </dl>
    </article>`).join('')
    : `<article class="move"><h4>Changed nothing</h4><p>It took ${r.steps} steps to check the ads and left every budget alone. A quiet week is a decision too.</p></article>`;
}
$('weeks').innerHTML = D.runs.map(r => {
  const n = r.moves.length;
  return `<button data-run="${r.run}">Week ${r.run}<span>Ending ${day(r.end)}</span><span>${n ? n + (n > 1 ? ' changes' : ' change') : 'No change'}</span></button>`;
}).join('');
$('weeks').addEventListener('click', e => { const b = e.target.closest('button'); if (b) showWeek(b.dataset.run); });
showWeek(D.runs.at(-1).run);

{
  const max = Math.max(...D.channels.map(c => c.now));
  $('channels').innerHTML = D.channels.map(c => {
    const status = c.now === 0 ? 'Stopped' : c.watched ? 'Keeping a close eye' : c.now < c.start ? 'Cut back' : c.now > c.start ? 'Spending more' : 'Left alone';
    return `<div class="channel" style="--c:var(--${c.id})"><strong>${dot(c.id)}${NAMES[c.id]}</strong>
      <div class="track">${c.now ? `<i style="width:${70 * c.now / max}%"></i>` : ''}<span>${usd(c.now)} a day</span></div>
      <small>${c.now === c.start ? 'Same as at the start' : `Was ${usd(c.start)} a day`}</small><small>${status}</small></div>`;
  }).join('');
}

// ---- Blind spot: 100 dots, each [who got the credit, where it really started] ----
const DOTS = D.of_100.flatMap(([credit, truth, n]) => Array(n).fill([credit, truth]));
$('dots').innerHTML = '<i></i>'.repeat(DOTS.length);
function showDots(truth) {
  $('see-clicks').setAttribute('aria-pressed', !truth);
  $('see-truth').setAttribute('aria-pressed', truth);
  const n = {};
  DOTS.forEach((d, i) => {
    const id = d[truth ? 1 : 0];
    n[id] = (n[id] ?? 0) + 1;
    $('dots').children[i].style.setProperty('--c', `var(--${id})`);
  });
  const google = v => DOTS.filter(d => d[v] === 'google_search').length;
  $('dots-say').textContent = truth
    ? `${n.ai_agent ?? 0} of them started with an AI assistant. Google ads started ${google(1)}, not ${google(0)}.`
    : `Google gets credit for ${google(0)} of them. AI assistants get none.`;
  if (!truth) n.ai_agent = 0;
  $('tally').innerHTML = Object.entries(n).sort((a, b) => b[1] - a[1])
    .map(([id, k]) => `<li>${dot(id)}<span>${NAMES[id]}</span><b>${k}</b></li>`).join('');
}
$('see-clicks').addEventListener('click', () => showDots(false));
$('see-truth').addEventListener('click', () => showDots(true));
showDots(false);

function showShare() {
  const [share, wrong] = D.what_if[$('share').value];
  const who = share ? `If ${share * 10} in 10 sales started with an AI assistant` : 'If nobody asked an AI assistant';
  $('share-say').textContent = `${who}, clicks would credit the wrong place for ${wrong} of every 100 sales.`;
}
$('share').max = D.what_if.length - 1;
$('share').addEventListener('input', showShare);
showShare();

// ---- Report card ----
{
  const all = D.runs.flatMap(r => r.moves.map(m => ({ ...m, run: r.run })));
  const good = all.filter(m => m.grade.right).length;
  $('grade-sub').textContent = `Because this shop is made up, we can look up the right answer. The agent can't. ${good} of its ${all.length} budget changes were good calls.`;
  const reason = ({ channel, grade: g, from, to }) => {
    if (g.none) return 'They had really stopped bringing in sales.';
    if (g.right) return to < from ? `They really were getting worse. The true ad cost for each sale had gone from ${usd(g.real_cost[0])} to ${usd(g.real_cost[1])}.`
      : `It was still working well. The true ad cost for each sale was ${usd(g.real_cost[1])}.`;
    if (to > from) return `It was already getting worse. The true ad cost for each sale had gone from ${usd(g.real_cost[0])} to ${usd(g.real_cost[1])}.`;
    return `Clicks made ${PLAIN[channel]} look worse, but nothing was wrong. It really started about ${Math.round(g.real_per_day[1])} sales a day, the same as ever. Other places were getting the credit.`;
  };
  $('grades').innerHTML = all.reverse().map(m => `<li><span class="mark ${m.grade.right ? '' : 'no'}">${m.grade.right ? '✓ Good call' : '✗ Mistake'}</span>
    <div><strong>Week ${m.run}: ${did(m).toLowerCase()} ${PLAIN[m.channel]}</strong><p>${reason(m)}</p></div></li>`).join('');

  const P = D.practice;
  $('practice-title').textContent = `It handled ${P.filter(p => p.passed).length} of ${P.length} practice shops correctly`;
  $('practice').innerHTML = P.map(p => `<li><span>${esc(p.about)}</span><span class="mark ${p.passed ? '' : 'no'}">${p.passed ? '✓ Passed' : '✗ Missed'}</span>
    ${p.missed ? `<small>${esc(p.missed)}</small>` : ''}</li>`).join('');
}

// ---- For marketers ----
{
  const M = D.marketer;
  const bold = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/^\*(.+)\*$/, '$1');
  let html = '', open = false;
  for (const line of M.memo.split('\n')) {                          // a small Markdown reader: headings, bullets, paragraphs
    const item = line.match(/^\s*(?:[-*]|\d+\.)\s+(.*)/);
    if (!!item !== open) { html += item ? '<ul>' : '</ul>'; open = !!item; }
    if (item) html += `<li>${bold(item[1])}</li>`;
    else if (line.startsWith('#')) html += `<h4>${bold(line.replace(/^#+\s*/, ''))}</h4>`;
    else if (line.trim()) html += `<p>${bold(line)}</p>`;
  }
  $('memo').innerHTML = html + (open ? '</ul>' : '');

  const models = Object.keys(M.models), pct = n => Math.round(100 * (n ?? 0)) + '%';
  $('models').innerHTML = `<div class="scroll"><table><thead><tr><th></th>${models.map(m => `<th>${esc(M.models[m])}</th>`).join('')}<th>Truth</th></tr></thead><tbody>` +
    Object.keys(NAMES).map(id => `<tr><th>${NAMES[id]}</th>${models.map(m => `<td>${pct(M.credit[id]?.[m])}</td>`).join('')}<td><b>${pct(M.truth[id])}</b></td></tr>`).join('') +
    `<tr><th>Credit in the wrong place</th>${models.map(m => `<td>${pct(M.wrong[m])}</td>`).join('')}<td></td></tr></tbody></table></div>
    <p>No model can credit AI assistants, because those buyers leave no click. That's why every column is wrong by at least AI's share.</p>`;
  $('tests').innerHTML = M.test.map(t => `<p><b>${esc(NAMES[t.channel] ?? t.channel)}</b></p><p>${esc(t.hypothesis)}</p><p>${esc(t.design)}</p>`).join('') || '<p>No test this week.</p>';
  $('steps').innerHTML = M.steps.map(s => `<li>${esc(s)}</li>`).join('');
  $('roas').textContent = `How much the shop earns for each $1 of ads. The agent aims for at least $${Number(M.target).toFixed(2)}.`;
  $('updated').textContent = `Data up to ${day(D.updated)}. The agent checks every Monday.`;
}
}
