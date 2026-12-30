// Shows the numbers in data.js. It works nothing out about the shop itself:
// site/build_app.py does the sums, and this file turns them into sentences.
{
const D = window.DATA;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const usd = n => '$' + Math.round(n).toLocaleString('en-US');
const day = s => new Date(s + 'T12:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

const NAMES = {
  google_search: 'Google Search ads', meta: 'Meta ads', email: 'Email',
  linkedin: 'LinkedIn ads', ai_agent: 'AI assistants', direct: 'Direct',
};
const PLAIN = { ...NAMES, email: 'email' };          // for use inside a sentence
const SURE = { high: 'High', medium: 'Medium', low: 'Low' };
const dot = id => `<span class="dot" style="--c:var(--${id})"></span>`;

// ---- Ad money per day, week by week (on the front page and on This week) ----
for (const box of document.querySelectorAll('.money')) {
  const part = name => box.querySelector(name);
  const { before, now, weekly } = D;
  const drop = (a, b) => Math.round(100 * (a - b) / a);
  const less = drop(before.spend, now.spend), sales = drop(before.sales, now.sales);
  const change = n => n === 0 ? 'about the same' : `${Math.abs(n)}% ${n > 0 ? 'lower' : 'higher'}`;
  part('figcaption').textContent = `Since the agent took over, ad spending is ${change(less)} and sales are ${change(sales)}`;
  const per = x => x.spend / x.sales, same = Math.round(now.sales) === Math.round(before.sales);
  const moved = (a, b) => Math.round(a) === Math.round(b) ? 'same as before' : `${b < a ? 'down' : 'up'} from ${usd(a)}`;
  part('.figures').innerHTML =
    `<div><b>${usd(now.spend)}</b><span>daily ad spend, ${moved(before.spend, now.spend)}</span></div>` +
    `<div><b>${same ? 'Still ' : ''}${Math.round(now.sales)}</b><span>sales a day${same ? '' : `, ${now.sales < before.sales ? 'down' : 'up'} from ${Math.round(before.sales)}`}</span></div>` +
    `<div><b>${usd(per(now))}</b><span>blended CPA, ${moved(per(before), per(now))}</span></div>`;

  const ids = ['linkedin', 'email', 'meta', 'google_search'];      // top of each bar to bottom
  const total = w => ids.reduce((sum, id) => sum + w.spend[id], 0);
  const max = Math.max(...weekly.map(total)) * 1.15;
  part('.spend').innerHTML = weekly.map((w, i) => `<div class="bar" data-i="${i}">` + ids.filter(id => w.spend[id] > 0)
    .map(id => `<i style="--c:var(--${id});height:${100 * w.spend[id] / max}%"></i>`).join('') + '</div>').join('');
  const first = weekly.findIndex(w => w.week > D.start_run);
  part('.spend').insertAdjacentHTML('beforeend', `<div class="start" style="left:${100 * first / weekly.length}%">Agent takes over</div>`);
  part('.key').innerHTML = [...ids].reverse().map(id => `<span>${dot(id)}${NAMES[id]}</span>`).join('');

  const rest = `Each bar is one week, ${day(weekly[0].week)} to ${day(D.updated)}. Its height is average daily ad spend.`;
  part('.read').textContent = rest;
  const show = e => {
    const w = weekly[e.target.closest('.bar')?.dataset.i];
    if (w) part('.read').textContent = `Week of ${day(w.week)}: ${usd(total(w))} a day on ads, about ${Math.round(w.sales)} sales a day.`;
  };
  part('.spend').addEventListener('pointerover', show);
  part('.spend').addEventListener('click', show);
  part('.spend').addEventListener('pointerleave', () => part('.read').textContent = rest);
}

// ---- Decisions ----
const did = m => m.to === 0 ? 'Stopped' : m.to < m.from ? 'Cut back' : m.from === 0 ? 'Restarted' : 'Spent more on';

function whyText({ channel, why: w, from, to }) {
  if (w.dry_days >= 7) return `${usd(w.dry_spend)} spent over ${w.dry_days} days with no attributed sales.`;
  if (!w.cost_recent) return 'Too few attributed sales to justify the spend.';
  const base = w.cost_recent >= 1.1 * w.cost_before ? w.cost_before : w.cost_start;
  const verb = w.cost_recent > base ? 'risen' : 'fallen';
  return `Reported CPA had ${verb} from about ${usd(base)} to ${usd(w.cost_recent)}.`;
}
const USUAL = D.weekly.filter(w => w.week <= D.start_run).map(w => Math.round(7 * w.sales));     // weekly sales before the agent
function nextText({ to, after: a }) {
  if (!a) return 'Too early to say. The next weekly check will look at it.';
  const shop = `Total sales were ${a.shop_sales[1]} that week, against ${a.shop_sales[0]} the week before. That's normal movement: they ran from ${Math.min(...USUAL)} to ${Math.max(...USUAL)} a week before the agent started.`;
  if (to === 0) return `It saved ${usd(a.spend[0] - a.spend[1])} in the first week. ${shop}`;
  if (!a.cost[0] || !a.cost[1]) return shop;
  return `A week later, reported CPA had gone from ${usd(a.cost[0])} to ${usd(a.cost[1])}. ${shop}`;
}
const didIt = m => m.to === 0 ? `stopped ${PLAIN[m.channel]}` : `${m.to < m.from ? 'cut' : 'raised'} ${PLAIN[m.channel]} from ${usd(m.from)} to ${usd(m.to)} a day`;
const and = a => a.length > 1 ? a.slice(0, -1).join(', ') + ' and ' + a.at(-1) : a[0];
// Google in one picture: ROAS as reported, with AI-started sales removed, and the target.
const times = n => n.toFixed(1) + 'x';                                // ROAS, such as 9.0x
function googleHtml({ back, part }, moved, chart = true) {
  const target = Number(D.marketer.target), real = part == null ? null : back * (1 - part), end = real ?? back;
  const bar = (name, n, color) => `<div style="--n:${100 * n / back};--c:var(--${color})"><span>${name}</span><i></i><b>${times(n)}</b></div>`;
  const few = part && Math.round(100 * part);
  const enough = end >= target;
  return `<p class="lead">${real == null ? 'The data was too weak this week to estimate how many Google sales started with an AI assistant.'
      : `Last-touch over-credits Google. The model estimates that about ${few} of every 100 sales credited to Google started with an AI assistant.`}
      ${enough && !moved ? `${real == null ? 'Reported ROAS is' : `Without them, ROAS drops from ${times(back)} to ${times(real)}. That's`} still far above the ${times(target)} target, so the agent kept the budget.` : ''}</p>${!chart ? '' : `
    <div class="back"><p>Google Search ROAS</p>
      ${bar('Reported (last-touch)', back, 'google_search')}${real == null ? '' : bar('AI-started sales removed', real, 'ai_agent')}${bar('Target', target, 'ink')}</div>`}`;
}
function costText({ cost_change: rose, alarm }) {
  if (!rose) return '';
  const pct = Math.round(100 * (rose - 1));
  return `The agent also tracks Google's CPA with AI-started sales removed, to catch a rise that reported CPA would hide. It's ${pct === 0 ? 'about the same as before' : `${pct > 0 ? 'up' : 'down'} ${Math.abs(pct)}%`}. ${alarm
    ? 'That passed the 40% alert, so the agent was warned.' : 'The alert is set at 40%.'}`;
}
const googleOf = r => ({ back: r.story.google_return, part: r.story.model?.part_of_google, cost_change: r.story.model?.cost_change, alarm: r.story.model?.alarm });
const movedGoogle = r => r.moves.some(m => m.channel === 'google_search');
// Ads that looked worse by the last click only, and that the agent rightly or wrongly left alone.
const leftAlone = r => Object.entries(r.story.clicks).filter(([id, c]) => c.rise === 'last click only' && !r.moves.some(m => m.channel === id))
  .map(([id]) => `${NAMES[id]} looked worse on last-touch only. It still started about as many sales on first-touch, so the agent left it alone.`);
function showWeek(run) {
  for (const b of $('weeks').children) b.setAttribute('aria-pressed', b.dataset.run == run);
  const r = D.runs.find(r => r.run == run);
  $('week').innerHTML = (r.moves.length ? r.moves.map(m => `
    <article class="move">
      <div><h4>${did(m)} ${PLAIN[m.channel]}</h4>
        <p class="amount">From ${usd(m.from)} a day to <b>${usd(m.to)} a day</b></p></div>
      <dl class="facts">
        <div><dt>Why</dt><dd>${whyText(m)}</dd></div>
        <div><dt>What happened next</dt><dd>${nextText(m)}</dd></div>
        <div><dt>Confidence</dt><dd>${esc(SURE[m.sure] ?? m.sure)}</dd></div>
        <div><dt>What would you have done?</dt><dd><div class="actions" data-right="${m.grade.right}"><button class="button quiet" data-say="yes">The same</button><button class="button quiet" data-say="no">Keep the budget</button></div>
          <p class="answer" aria-live="polite"></p></dd></div>
      </dl>
    </article>`).join('')
    : '<article class="move"><h4>Changed nothing</h4><p>It reviewed every channel and found no good reason to move budget.</p></article>')
    + leftAlone(r).map(t => `<p class="note">${t}</p>`).join('')
    + `<h3>${movedGoogle(r) ? 'What it saw in Google Search' : 'Why it kept Google Search'}</h3>${googleHtml(googleOf(r), movedGoogle(r), false)}<p class="sub">${costText(googleOf(r))}</p>
      <p class="sub"><a href="#model">How the estimate works</a></p>`;
}
$('weeks').innerHTML = D.runs.map(r => {
  const n = r.moves.length;
  return `<button data-run="${r.run}">Week ${r.run}<span>Ending ${day(r.end)}</span><span>${n ? n + (n > 1 ? ' changes' : ' change') : 'No change'}</span></button>`;
}).join('');
$('weeks').addEventListener('click', e => { const b = e.target.closest('button'); if (b) showWeek(b.dataset.run); });
$('week').addEventListener('click', e => {
  const b = e.target.closest('[data-say]'); if (!b) return;
  const right = b.parentNode.dataset.right === 'true';
  for (const x of b.parentNode.children) x.setAttribute('aria-pressed', x === b);
  b.parentNode.nextElementSibling.innerHTML = `<b>${(b.dataset.say === 'yes') === right ? 'Good call.' : 'Not this time.'}</b> The agent's change was ${right ? 'right' : 'a mistake'}. <a href="#results">See why</a>`;
});
const lastChange = D.runs.findLast(r => r.moves.length) ?? D.runs.at(-1);     // open on a week where something happened
showWeek(lastChange.run);
if (D.replayed) $('replay-note').innerHTML = `Weeks 1 to ${D.runs.filter(r => r.first_time).length} were run twice, because the first time the agent didn't have the AI estimate. This is the second run. <a href="#results">Compare the two</a>`;

// ---- Overview: did it work, what did it do, how did the model help, and was it right? ----
{
  const now = D.runs.at(-1), M = D.model, less = D.before.spend - D.now.spend, held = Math.round(D.before.sales - D.now.sales);
  const of100 = x => Math.round(100 * x), truth = now.story.true_ai, off = x => Math.abs(of100(x) - truth);
  $('home-title').textContent = Math.abs(less) < 20 ? 'Ad spend is about the same as before'
    : `The agent ${less > 0 ? 'cut' : 'raised'} ad spend by ${usd(Math.abs(less))} a day${Math.abs(held) <= 1 ? ', and sales held steady' : ''}`;
  $('proof').innerHTML = M.reliable
    ? `Prologue estimates that ${of100(M.share)} of every 100 sales started with an AI assistant. Last-touch says 0, the survey alone says ${of100(M.survey)}, and the truth is ${truth}. <a href="#home-check">See the check</a>`
    : 'The data was too weak this week, so the model gave no estimate.';

  $('money-note').textContent = 'The figures compare the three weeks before the agent\'s first change with the latest three weeks. Any single week can be higher or lower.';

  // The front page's two answers, in one line each.
  $('ask-start').innerHTML = M.reliable
    ? `<b>${of100(M.share)} of every 100 sales</b>started with an AI assistant, by its estimate. Last-touch says 0, and the truth is ${truth}.` : '<b>No estimate this week</b>The data was too weak, so the model abstained.';
  const google = D.of_100.filter(([credit]) => credit === 'google_search'), dots = rows => rows.reduce((n, r) => n + r[2], 0);
  $('beat-credit').textContent = `Last-touch rewards the final step, often a search for your brand. In the demo shop, Google gets credit for ${dots(google)} of every 100 sales. Only ${dots(google.filter(r => r[1] === 'google_search'))} really started there. Another ${dots(google.filter(r => r[1] === 'ai_agent'))} started with an AI assistant, and the rest with other channels.`;
  const C = D.software.companies, mean = k => (Math.round(C.reduce((n, c) => n + c[k], 0) / C.length / 10) * 10).toLocaleString('en-US');
  $('ask-proof').innerHTML = `<b>Does it work?</b> We tested it on ${C.length} synthetic B2B companies where many AI buyers skipped the survey. On average, ${mean('true')} sign-ups started with AI. The survey found ${mean('survey')}. Prologue estimated ${mean('model')}.`;
  $('ask-spend').innerHTML = `<b>${Math.abs(less) < 20 ? 'About the same ad spend' : `${usd(Math.abs(less))} a day ${less > 0 ? 'less' : 'more'} in ad spend`}</b>${Math.abs(held) <= 1 ? 'Sales held steady.' : `Sales went from ${Math.round(D.before.sales)} to ${Math.round(D.now.sales)} a day.`}${M.reliable && !movedGoogle(now) ? ' The estimate supported keeping the Google budget.' : ''}`;

  // One row for each ad: what the agent did about it, and the reason.
  const Google = googleOf(now), target = Number(D.marketer.target);
  $('choices').innerHTML = [...D.channels].sort((a, b) => Math.abs(b.now - b.start) - Math.abs(a.now - a.start) || b.now - a.now).map(c => {
    const run = D.runs.findLast(r => r.moves.some(m => m.channel === c.id)), m = run?.moves.find(m => m.channel === c.id);
    const what = !m ? 'Kept' : m.to === 0 ? 'Stopped' : m.to < m.from ? 'Cut' : 'Raised';
    const real = Google.back * (1 - (Google.part ?? 0));
    const why = m ? whyText(m)
      : c.id === 'google_search' && real >= target ? `ROAS is ${times(real)}${Google.part == null ? '' : ' even with AI-started sales removed'}, against a target of ${times(target)}.`
      : c.cost ? `Still converting, at a reported CPA of about ${usd(c.cost)}.` : 'The agent found no good reason to change it.';
    return `<article class="choice"><p class="what">${what}</p><div><h3>${dot(c.id)}${NAMES[c.id]}</h3><p class="amount">${c.now === c.start ? `${usd(c.now)} a day` : `${usd(c.start)} a day, now <b>${usd(c.now)}</b>`}</p></div><p>${why}</p></article>`;
  }).join('');

  $('helped').innerHTML = googleHtml(Google, movedGoogle(now))
    + (movedGoogle(now) || Google.part == null ? '' : '<p class="note">Here the estimate supported a decision. It didn\'t change a budget.</p>');
  $('cost-check').textContent = costText(Google);

  // The estimate next to the clicks, the survey alone and the truth.
  const bar = (name, n, color) => `<div style="--n:${100 * n / 40};--c:var(--${color})"><span>${name}</span><i></i><b>${n}</b></div>`;
  $('check').innerHTML = `<div class="back" id="home-check"><p>AI-started sales, out of every 100</p>
    ${bar('Last-touch', 0, 'google_search')}${M.reliable ? bar('Survey alone', of100(M.survey), 'direct') + bar('Model', of100(M.share), 'ai_agent') : ''}${bar('Ground truth', truth, 'ink')}</div>`;
  const all = D.runs.flatMap(r => r.moves), right = all.filter(m => m.grade.right).length;
  const missed = D.runs.flatMap(r => r.skipped.filter(m => m.grade.right).map(m => ({ ...m, run: r.run })));
  $('verdict').innerHTML = [
    M.reliable && [off(M.share) <= 3 ? 'The model was close' : `The model was off by ${off(M.share)}`,
      off(M.survey) <= 3 ? `${off(M.share) <= 3 ? 'So was the survey alone' : 'The survey alone was close'}, because AI buyers in this shop answer it as often as everyone else. There's no non-response bias to correct.`
        : `The survey alone was off by ${off(M.survey)}.`],
    [`${right} of ${all.length} budget changes were right`, right < all.length ? 'The rest were mistakes.' : all.every(m => m.to < m.from) ? 'Real CPA had risen, or sales had stopped, on every channel it cut.' : 'Each one matched the truth.'],
    ...missed.map(m => [`It missed one in week ${m.run}`, `It left ${PLAIN[m.channel]} alone, when cutting ${m.channel === 'email' ? 'it' : 'them'} again would have been right. Its real CPA was still high.`]),
    ['Where the model can fail', 'If AI buyers skip the survey and browse like everyone else, it undercounts them.'],
  ].filter(Boolean).map(([b, t]) => `<li><b>${b}</b><span>${t}</span></li>`).join('');
}

// ---- Blind spot: 100 dots, each [who got the credit, where it really started] ----
const DOTS = D.of_100.flatMap(([credit, truth, n]) => Array(n).fill([credit, truth]));
const google = v => DOTS.filter(d => d[v] === 'google_search').length;
const VIEWS = {
  clicks: { from: 'The shop\'s own records, on last-touch attribution', color: DOTS.map(d => d[0]),
    say: () => `Google gets credit for ${google(0)} of 100 sales. AI assistants get none.` },
  model: { from: 'An estimate. The model never sees the ground truth', color: modelDots(DOTS.map(d => d[0]), D.model.dots),
    say: n => `The model estimates that ${n.ai_agent} started with an AI assistant. It moves those out of Google and Direct.` },
  truth: { from: 'Ground truth', color: DOTS.map(d => d[1]),
    say: n => `${n.ai_agent} really started with an AI assistant. Google ads started ${google(1)}, not ${google(0)}.` },
};
// The model says how many, not which ones. These dots show the right number, not named buyers.
function modelDots(credit, moved) {
  const color = [...credit];
  for (const [id, n] of Object.entries(moved ?? {})) {
    const last = color.lastIndexOf(id);
    color.fill('ai_agent', last - n + 1, last + 1);
  }
  return color;
}
$('dots').innerHTML = '<i></i>'.repeat(DOTS.length);
function showDots(name) {
  for (const b of $('views').children) b.setAttribute('aria-pressed', b.dataset.view === name);
  const view = VIEWS[name], n = { ai_agent: 0 };
  view.color.forEach((id, i) => {
    n[id] = (n[id] ?? 0) + 1;
    $('dots').children[i].style.setProperty('--c', `var(--${id})`);
  });
  $('dots-say').textContent = view.say(n);
  $('dots-from').textContent = view.from + '.';
  $('tally').innerHTML = Object.entries(n).sort((a, b) => b[1] - a[1])
    .map(([id, k]) => `<li>${dot(id)}<span>${NAMES[id]}</span><b>${k}</b></li>`).join('');
}
$('views').addEventListener('click', e => { const b = e.target.closest('button'); if (b) showDots(b.dataset.view); });
if (!D.model.reliable) $('views').children[1].remove();
showDots('clicks');

function showShare() {
  const [share, wrong] = D.what_if[$('share').value];
  const who = share ? `If ${share * 10} in 10 sales started with an AI assistant` : 'If nobody asked an AI assistant';
  $('share-say').textContent = `${who}, last-touch would credit the wrong source for ${wrong} of every 100 sales.`;
}
$('share').max = D.what_if.length - 1;
$('share').addEventListener('input', showShare);
showShare();

// ---- The model ----
{
  const M = D.model, n = x => x.toLocaleString('en-US'), pc = x => (100 * x).toFixed(1) + '%';
  const bars = ([what, ai, other]) => `<div class="pair">${what}, out of 100
    <div><span>AI buyers</span><span><i style="--n:${ai};--c:var(--ai_agent)"></i>${ai}</span></div>
    <div><span>Everyone else</span><span><i style="--n:${other};--c:var(--direct)"></i>${other}</span></div></div>`;
  $('how').innerHTML = [
    ['1. Select the ambiguous sales', `${n(M.unclear)} sales are credited to Google or Direct. That's where AI-started sales end up.`],
    ['2. Train on self-reported attribution', `${n(M.answered)} of those buyers answered "How did you hear about us?", and ${n(M.said_ai)} pointed to AI. Those answers are the labels for a logistic regression, split 80/20 into training and held-out data. The features are on-site behavior, such as search type, landing page, pages viewed and days to purchase. For example:${M.clues.map(bars).join('')}`],
    ['3. Score the non-responders', `The other ${n(M.unclear - M.answered)} skipped the survey, but their behavior is on record. Each one gets a probability of having started with AI.`],
    ['4. Correct for non-response', 'AI buyers may skip the survey more or less often than others, so the share learned from people who answered can be wrong for people who skipped. Label shift correction adjusts every probability until the group is consistent with its own average. It assumes AI buyers behave the same whether or not they answer.'],
    ['5. Add it up, with a range', M.reliable
      ? `The total is ${n(M.people)} sales, and the ground truth is ${n(M.true_people)}. As a share of all sales, that's ${pc(M.share)}. Retraining on 200 bootstrap resamples gives a 90% range of ${pc(M.range[0])} to ${pc(M.range[1])}. The range covers sampling noise, not bias.`
      : `This week it abstained: ${esc(M.reasons.join('; '))}.`],
  ].map(([b, t]) => `<li><b>${b}</b><div>${t}</div></li>`).join('');
}

// ---- Classifier test: 20 synthetic software companies, where AI buyers skip the survey ----
{
  const T = D.software, C = T.companies, n = x => x.toLocaleString('en-US'), ten = x => n(Math.round(x / 10) * 10);
  const mean = name => C.reduce((sum, c) => sum + c[name], 0) / C.length;
  const closer = C.filter(c => Math.abs(c.model - c.true) < Math.abs(c.survey - c.true)).length;
  $('test-lead').textContent = `A backtest on ${C.length} synthetic B2B software companies. A real company never has this ground truth, so synthetic data is what lets us measure the error. Each had about ${n(Math.round(T.signups / 100) * 100)} sign-ups credited to Google or Direct, and about ${ten(mean('true'))} of them really started with an AI assistant.`;
  const row = (name, about, id, color) => `<div style="--n:${100 * mean(id) / mean('true')};--c:var(--${color})"><span><b>${name}</b>${about}</span><i></i><strong>${ten(mean(id))}</strong></div>`;
  $('counts').innerHTML = row('The survey alone', 'Self-reported attribution, with a follow-up question', 'survey', 'direct')
    + row('The classifier', 'Survey answers plus on-site behavior, corrected for non-response', 'model', 'ai_agent')
    + row('Ground truth', 'How many really started with AI', 'true', 'ink');
  const span = id => `${ten(Math.min(...C.map(c => c[id])))} to ${ten(Math.max(...C.map(c => c[id])))}`;
  $('counts-note').textContent = `Each bar is the average of ${C.length} companies. From company to company, the survey counted ${span('survey')}, the classifier ${span('model')}, and the truth was ${span('true')}.`;
  $('test-result').innerHTML = `<b>The classifier was ${ten(mean('true') - mean('model'))} short on average, and closer than the survey at ${closer === C.length ? `all ${C.length}` : `${closer} of the ${C.length}`} companies.</b> The survey was ${ten(mean('true') - mean('survey'))} short.`;
  $('test-shop').textContent = 'Little non-response bias. AI buyers answer the survey about as often as everyone else. ' + (D.model.reliable
    ? `So the survey is already close: it says ${Math.round(100 * D.model.survey)} of every 100 sales, and the truth is ${D.runs.at(-1).story.true_ai}. There's little left for the classifier to fix.` : 'So there is less for the classifier to fix.');
  $('test-fail').textContent = `It assumes AI buyers who skip the survey behave like those who answer. If they all browsed like everyone else instead, it would count about ${ten(T.blend_in.model)} of ${ten(T.blend_in.true)}, and the survey's ${ten(T.blend_in.survey)} would be closer. It now abstains when it lands below the survey. ${T.blend_in_below_survey === C.length ? `That caught this case at all ${C.length} companies` : `That caught it at ${T.blend_in_below_survey} of ${C.length} companies`}, but a milder version could slip through.`;
  $('home-test').innerHTML = `<p><b>The model matters most when AI buyers skip the survey.</b> In a backtest on ${C.length} synthetic B2B companies where they did, the survey counted ${ten(mean('survey'))} of about ${ten(mean('true'))} AI buyers. The model counted ${ten(mean('model'))}.</p><a class="button quiet" href="#test">See the test</a>`;

  // Typical miss by how differently AI buyers behave.
  const lines = [['The survey alone', T.miss.survey, 'direct', ''], ['Classifier, 500 answers', T.miss['500'], 'ai_agent', '5 5'], ['Classifier, 2,000 answers', T.miss['2000'], 'ai_agent', '']];
  const X = T.strengths, top = 1100, x = i => 100 * i / (X.length - 1), y = v => 100 - 100 * v / top;
  $('plot').innerHTML = [0, 500, 1000].map(v => `<s style="top:${y(v)}%"><small>${n(v)}</small></s>`).join('')
    + `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${lines.map(([, m, c, dash]) =>
      `<polyline points="${m.map((v, i) => `${x(i)},${y(v)}`).join(' ')}" style="stroke:var(--${c})" stroke-dasharray="${dash}"/>`).join('')}</svg><u hidden></u>`;
  $('plot').insertAdjacentHTML('beforebegin', `<p class="key">${lines.map(([name, , c, dash]) => `<span><i class="${dash && 'dash'}" style="--c:var(--${c})"></i>${name}</span>`).join('')}</p>`);
  const rest = `On the right, with 2,000 answers, the classifier was off by about ${ten(T.miss['2000'].at(-1))} people on average, and the survey by about ${ten(T.miss.survey.at(-1))}. On the left, neither works.`;
  const where = i => i === 0 ? 'No behavioral signal' : i === X.length - 1 ? 'Strong signal' : `Signal strength ${X[i]} of 1`;
  $('plot-read').textContent = rest;
  const show = e => {
    const box = $('plot').getBoundingClientRect(), i = Math.max(0, Math.min(X.length - 1, Math.round((X.length - 1) * (e.clientX - box.left) / box.width)));
    const mark = $('plot').querySelector('u'); mark.hidden = false; mark.style.left = x(i) + '%';
    $('plot-read').textContent = `${where(i)}. Average error: ${lines.map(([name, m]) => `${name[0].toLowerCase() + name.slice(1)} ${ten(m[i])}`).join('; ')}.`;
  };
  $('plot').addEventListener('pointermove', show);
  $('plot').addEventListener('click', show);
  $('plot').addEventListener('pointerleave', () => { $('plot').querySelector('u').hidden = true; $('plot-read').textContent = rest; });
  $('plot-table').innerHTML = `<table><thead><tr><th>Average error, in people</th>${lines.map(l => `<th>${l[0]}</th>`).join('')}</tr></thead><tbody>${X.map((_, i) =>
    `<tr><th>${where(i)}</th>${lines.map(l => `<td>${n(l[1][i])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}

// ---- Report card ----
{
  const all = D.runs.flatMap(r => r.moves.map(m => ({ ...m, run: r.run })));
  const good = all.filter(m => m.grade.right).length;
  const missed = D.runs.flatMap(r => r.skipped).filter(m => m.grade.right).length;
  $('grade-sub').textContent = `Graded against the ground truth, which exists because the data is synthetic. The agent never sees it. Real CPA counts the sales a channel truly started. ${good} of its ${all.length} budget changes were good calls.${missed ? ` It also left alone ${missed === 1 ? 'one channel' : `${missed} channels`} it should have cut.` : ''}`;
  const reason = ({ channel, grade: g, from, to, why: w }) => {
    if (g.none) return 'They had really stopped bringing in sales.';
    if (g.right) return to < from ? `Performance really had dropped. Real CPA had gone from ${usd(g.real_cost[0])} to ${usd(g.real_cost[1])}.${w.cost_recent > g.real_cost[1] ? ` Reported CPA was higher, at ${usd(w.cost_recent)}, because last-touch misses some of the sales it started.` : ''}`
      : `It was still working well. Real CPA was ${usd(g.real_cost[1])}.`;
    if (to > from) return `It was already getting worse. Real CPA had gone from ${usd(g.real_cost[0])} to ${usd(g.real_cost[1])}.`;
    const c = g.credit;
    return `On last-touch, it had dropped from ${g.credited_per_week[0]} sales a week to ${g.credited_per_week[1]}. In truth, it was steady: ${g.real_per_week[0]} a week before, ${g.real_per_week[1]} now. Many of its buyers clicked something else last, usually Google.</p>
      <p>The agent did compare five attribution models. Last-touch gave it ${c.last_click} of every 100 sales, the most generous model gave it ${c.highest}, and the ground truth was ${c.true}. That's why it made a small cut and not a big one. But those comparisons cover the whole period, so they couldn't show that the recent drop wasn't real.`;
  };
  $('grades').innerHTML = all.reverse().map(m => `<li><span class="mark ${m.grade.right ? '' : 'no'}">${m.grade.right ? '✓ Good call' : '✗ Mistake'}</span>
    <div><strong>Week ${m.run}: ${did(m).toLowerCase()} ${PLAIN[m.channel]}</strong><p>${reason(m)}</p></div></li>`).join('');

  // The replay against the first time, both ways: mistakes it avoided and good changes it skipped.
  if (D.replayed) {
    const skipped = D.runs.flatMap(r => r.skipped.map(m => ({ ...m, run: r.run })));
    const again = D.runs.filter(r => r.first_time);
    const quiet = again.every(r => r.story.model && !r.story.model.alarm && !r.moves.some(m => m.channel === 'google_search'));
    const row = (ok, title, text) => `<li><span class="mark ${ok ? '' : 'no'}">${ok ? '✓ Better' : '✗ Worse'}</span><div><strong>${title}</strong><p>${text}</p></div></li>`;
    $('versus').innerHTML = skipped.map(m => row(!m.grade.right, `Week ${m.run}: it didn't cut ${PLAIN[m.channel]} this time`, m.grade.right
      ? `That cut would have been right. Real CPA was ${usd(m.grade.real_cost[1])}, up from ${usd(m.grade.real_cost[0])} at the start. The agent saw that reported CPA had stopped rising and ROAS was still above target, so it asked for a test instead.`
      : `That cut had been a mistake. Real CPA was about ${usd(m.grade.real_cost[1])} the whole time.`)).join('')
      + (quiet ? `<li><span class="mark off">– Same</span><div><strong>Google: no change either way</strong><p>The AI estimate didn't change any Google budget. It did show that ROAS stays far above target with AI-started sales removed.</p></div></li>` : '');
    $('versus-box').hidden = false;
  }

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
    <p>No attribution model can credit AI assistants, because they leave no touch. So every column is wrong by at least AI's share.</p>`;
  $('tests').innerHTML = M.test.map(t => `<p><b>${esc(NAMES[t.channel] ?? t.channel)}</b></p><p>${esc(t.hypothesis)}</p><p>${esc(t.design)}</p>`).join('') || '<p>No test this week.</p>';
  $('steps').innerHTML = M.steps.map(s => `<li>${esc(s)}</li>`).join('');
  $('roas').textContent = `Revenue for each $1 of ad spend. The target here is ${times(Number(M.target))}.`;
  $('rule-up').textContent = `It can't raise a channel's budget by more than ${M.max_increase} in one week.`;
  $('rule-bar').textContent = `The target here is ${times(Number(M.target))}. You could set your own.`;
  $('updated').textContent = `Data up to ${day(D.updated)}. The agent checks every Monday.`;
}

// ---- Your accounts: what the agent could do with what a visitor has. Nothing leaves the page. ----
{
  const form = $('setup');
  const list = a => a.length > 1 ? a.slice(0, -1).join(', ') + ' and ' + a.at(-1) : a[0];
  const wait = months => months < 1 ? `about ${Math.max(1, Math.round(months * 4.3))} weeks`.replace(/^about 1 weeks/, 'about a week')
    : months < 1.5 ? 'about a month' : months <= 24 ? `about ${Math.round(months)} months` : 'more than two years';
  function show() {
    const has = name => form.elements[name].checked;
    const ads = ['google_search', 'meta', 'linkedin', 'email'].filter(has).map(id => PLAIN[id]);
    const monthly = Number($('monthly').value), months = 500 / (monthly * D.model.answers_per_sale), checks = ads.length && has('orders');
    const rows = [
      ['A weekly budget review', checks, checks ? `It would watch ${list(ads)}.` : ads.length ? 'It needs conversions to work out CPA and ROAS.' : 'It needs at least one channel.'],
      ['Attribution across five models', checks && has('visits'), !checks ? 'It needs the weekly review first.' : has('visits') ? 'It would compare first-touch, last-touch and multi-touch credit.' : 'Without web analytics, only last-touch is available.'],
      ['An estimate of AI-started sales', has('orders') && has('visits') && has('survey') && monthly > 0 && months <= 24,
        !has('orders') || !has('visits') || !has('survey') ? 'It needs conversions, web analytics and self-reported attribution.'
          : monthly > 0 ? `It needs at least 500 survey answers it can learn from. At ${monthly.toLocaleString('en-US')} conversions a month, that would take ${wait(months)}, if your buyers answer as often as this demo shop's.` : 'Enter your conversions a month to see how long it would take.'],
    ];
    $('get').innerHTML = rows.map(([b, ok, t]) => `<li><span class="mark ${ok ? '' : 'off'}" aria-label="${ok ? 'Yes' : 'Not yet'}">${ok ? '✓' : '–'}</span><div><b>${b}</b><p>${esc(t)}</p></div></li>`).join('');
  }
  form.addEventListener('input', show);
  form.addEventListener('submit', e => e.preventDefault());
  show();
}

// ---- Screens: the address after # picks one ----
{
  const OLD = { top: 'welcome', 'blind-spot': 'sales', 'report-card': 'results', marketers: 'decisions' };   // links from the first version
  const screens = [...document.querySelectorAll('.screen')];
  function go(moved) {
    const name = location.hash.slice(1), id = OLD[name] ?? name, spot = id ? $(id) : null;     // a screen, or a place on one
    const now = spot?.closest('.screen') ?? screens[0];
    for (const s of screens) s.hidden = s !== now;
    document.body.dataset.screen = now.id;
    for (const a of document.querySelectorAll('.side nav a')) {
      const on = a.hash === '#' + now.id;
      if (on) { a.setAttribute('aria-current', 'page'); a.parentNode.scrollLeft = a.offsetLeft - 60; } else a.removeAttribute('aria-current');
    }
    const h1 = now.querySelector('h1');
    document.title = now === screens[0] ? 'Prologue' : `${h1.textContent} | Prologue`;
    if (spot && spot !== now) return spot.scrollIntoView({ block: id === 'home-check' ? 'center' : 'start' });
    if (!moved) return;
    scrollTo(0, 0);
    h1.tabIndex = -1; h1.focus({ preventScroll: true });
  }
  addEventListener('hashchange', () => go(true));
  go(false);
}
}
