// Shows the numbers in data.js. It works nothing out about the shop itself:
// site/build_app.py does the sums, and this file turns them into sentences.
{
const D = window.DATA;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const usd = n => '$' + Math.round(n).toLocaleString('en-US');
const day = s => new Date(s + 'T12:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

const NAMES = {
  google_search: 'Google ads', meta: 'Facebook and Instagram ads', email: 'Email newsletter',
  linkedin: 'LinkedIn ads', ai_agent: 'AI assistants like ChatGPT', direct: 'Unknown',
};
const PLAIN = { ...NAMES, email: 'the email newsletter' };          // for use inside a sentence
const SURE = { high: 'Very sure', medium: 'Fairly sure', low: 'Not very sure' };
const dot = id => `<span class="dot" style="--c:var(--${id})"></span>`;

// ---- Ad money per day, week by week (on the front page and on This week) ----
for (const box of document.querySelectorAll('.money')) {
  const part = name => box.querySelector(name);
  const { before, now, weekly } = D;
  const drop = (a, b) => Math.round(100 * (a - b) / a);
  const less = drop(before.spend, now.spend), sales = drop(before.sales, now.sales);
  const change = n => n === 0 ? 'about the same' : `${Math.abs(n)}% ${n > 0 ? 'lower' : 'higher'}`;
  part('figcaption').textContent = `Since the agent took over, ad spending is ${change(less)} and sales are ${change(sales)}`;
  part('.figures').innerHTML =
    `<div><b>${usd(now.spend)}</b><span>on ads a day, was ${usd(before.spend)}</span></div>` +
    `<div><b>${Math.round(now.sales)}</b><span>sales a day, was ${Math.round(before.sales)}</span></div>`;

  const ids = ['linkedin', 'email', 'meta', 'google_search'];      // top of each bar to bottom
  const total = w => ids.reduce((sum, id) => sum + w.spend[id], 0);
  const max = Math.max(...weekly.map(total)) * 1.15;
  part('.spend').innerHTML = weekly.map((w, i) => `<div class="bar" data-i="${i}">` + ids.filter(id => w.spend[id] > 0)
    .map(id => `<i style="--c:var(--${id});height:${100 * w.spend[id] / max}%"></i>`).join('') + '</div>').join('');
  const first = weekly.findIndex(w => w.week > D.start_run);
  part('.spend').insertAdjacentHTML('beforeend', `<div class="start" style="left:${100 * first / weekly.length}%">Agent takes over</div>`);
  part('.key').innerHTML = [...ids].reverse().map(id => `<span>${dot(id)}${NAMES[id]}</span>`).join('');

  const rest = `Each bar is one week, ${day(weekly[0].week)} to ${day(D.updated)}. Its height is the ad money spent per day.`;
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
// One week as a story: what the clicks said, what the model said, what the agent decided.
const didIt = m => m.to === 0 ? `stopped ${PLAIN[m.channel]}` : `${m.to < m.from ? 'cut' : 'raised'} ${PLAIN[m.channel]} from ${usd(m.from)} to ${usd(m.to)} a day`;
const and = a => a.length > 1 ? a.slice(0, -1).join(', ') + ' and ' + a.at(-1) : a[0];
const mini = colors => `<div class="dots mini" aria-hidden="true">${colors.map(id => `<i style="--c:var(--${id})"></i>`).join('')}</div>`;
function storyHtml(r) {
  const s = r.story, m = s.model, dots = s.of_100.flatMap(([c, , n]) => Array(n).fill(c)), g = s.clicks.google_search;
  const jumped = Object.entries(s.clicks).filter(([, c]) => c.rise === 'confirmed' || c.rise === 'last click only');
  const clicks = `${mini(dots)}<p>Of every 100 sales so far, Google gets credit for <b>${dots.filter(c => c === 'google_search').length}</b>. AI assistants get <b>none</b>.</p>
    <p>Google looks cheap, at ${usd(g.last[1])} in ads for each sale.</p>
    ${jumped.map(([id, c]) => `<p>${NAMES[id]} looked worse: the ad cost for each sale went from ${usd(c.last[0])} to ${usd(c.last[1])}.</p>`).join('')}`;
  let model = '<p>The model wasn\'t switched on this week.</p>';
  if (m) {
    const pct = m.cost_change && Math.round(100 * (m.cost_change - 1));
    model = (m.reliable ? `${mini(modelDots(dots, m.dots))}<p>About <b>${Math.round(100 * m.share)} of every 100</b> sales started with an AI assistant. The answer key says ${s.true_ai}.</p>
      <p>That includes ${Math.round(100 * m.part_of_google)} of every 100 sales credited to Google.</p>`
      : `<p><b>"I can't answer this week."</b> ${esc(m.reasons.join('; '))}.</p>`)
      + (m.cost_change ? `<p>Without AI buyers, Google's cost for each sale is ${pct >= 0 ? `up ${pct}%` : `down ${-pct}%`} lately. ${m.alarm ? 'That\'s past 40%, so <b>the warning rang</b>.' : 'The warning rings at 40%, so it stayed quiet.'}</p>` : '');
  }
  const touched = id => r.moves.some(x => x.channel === id);
  const kept = jumped.filter(([id, c]) => c.rise === 'last click only' && !touched(id)).map(([id, c]) =>
    `<p>It left ${PLAIN[id]} alone. Counting the first click, the ad cost for each sale only went from $${c.first[0].toFixed(2)} to $${c.first[1].toFixed(2)}. Buyers still started there and clicked something else last.</p>`).join('');
  const decided = `<p class="say">${r.moves.length ? 'It ' + and(r.moves.map(didIt)) + '.' : 'It changed nothing.'}</p>
    ${touched('google_search') ? '' : '<p>It left Google alone.</p>'}${kept}
    ${r.first_time ? `<p class="then">The first time, without the model or the newsletter fix, it ${r.first_time.length ? and(r.first_time.map(didIt)) : 'changed nothing'}.</p>` : ''}`;
  return `<ol class="story three"><li><b>What the clicks said</b>${clicks}</li><li><b>What the model said</b>${model}</li><li><b>What the agent decided</b>${decided}</li></ol>`;
}
function showWeek(run) {
  for (const b of $('weeks').children) b.setAttribute('aria-pressed', b.dataset.run == run);
  const r = D.runs.find(r => r.run == run);
  $('week').innerHTML = storyHtml(r) + (r.moves.length ? r.moves.map(m => `
    <article class="move">
      <div><h4>${did(m)} ${PLAIN[m.channel]}</h4>
        <p class="amount">From ${usd(m.from)} a day to <b>${usd(m.to)} a day</b></p></div>
      <dl class="facts">
        <div><dt>Why</dt><dd>${whyText(m)}</dd></div>
        <div><dt>What happened next</dt><dd>${nextText(m)}</dd></div>
        <div><dt>How sure it was</dt><dd>${esc(SURE[m.sure] ?? m.sure)}</dd></div>
        <div><dt>Was it right?</dt><dd class="mark ${m.grade.right ? '' : 'no'}">${m.grade.right ? 'Yes' : 'No'}, <a href="#results">see why</a></dd></div>
      </dl>
    </article>`).join('')
    : `<article class="move"><h4>Changed nothing</h4><p>It took ${r.steps} steps to check the ads and left every budget alone. A quiet week is a decision too.</p></article>`);
  $('week').insertAdjacentHTML('beforeend', `<p class="used">${dot('ai_agent')}${r.used_model
    ? 'The agent read the model\'s estimate before deciding.' : r.story.model ? 'The model\'s estimate was ready, but the agent didn\'t open it this week.' : 'The AI model wasn\'t switched on yet this week.'} <a href="#model">How the model works</a></p>`);
}
$('weeks').innerHTML = D.runs.map(r => {
  const n = r.moves.length;
  return `<button data-run="${r.run}">Week ${r.run}<span>Ending ${day(r.end)}</span><span>${n ? n + (n > 1 ? ' changes' : ' change') : 'No change'}</span></button>`;
}).join('');
$('weeks').addEventListener('click', e => { const b = e.target.closest('button'); if (b) showWeek(b.dataset.run); });
showWeek(D.runs.at(-1).run);
if (D.replayed) $('replay-note').textContent = `Weeks 1 to ${D.runs.filter(r => r.first_time).length} are a replay. The agent first ran them without the model. On ${day(D.replayed)}, the same made-up shop started again with the model on and a fix for how the newsletter gets credit. Each week, the agent saw only what had happened so far.`;

{
  const max = Math.max(...D.channels.map(c => c.now));
  $('channels').innerHTML = D.channels.map(c => {
    const status = c.now === 0 ? 'Stopped' : c.watched ? 'Keeping a close eye' : c.now < c.start ? 'Cut back' : c.now > c.start ? 'Spending more' : 'Left alone';
    return `<div class="channel" style="--c:var(--${c.id})"><strong>${dot(c.id)}${NAMES[c.id]}</strong>
      <div class="track">${c.now ? `<i style="width:${70 * c.now / max}%"></i>` : ''}<span>${usd(c.now)} a day</span></div>
      <small>${c.now === c.start ? 'Same as at the start' : `Was ${usd(c.start)} a day`}</small><small>${status}</small></div>`;
  }).join('');
}

// ---- This week: the latest change, and what the visitor would do about it ----
{
  const r = D.runs.at(-1), n = r.moves.length;
  $('home-title').textContent = n ? `This week: ${n} ${n > 1 ? 'changes' : 'change'} to look at` : 'This week: nothing to change';
  $('home-sub').textContent = `From the check on ${day(r.end)}, week ${r.run} with this shop.${r.first_time ? ' From a replay with the model switched on.' : ''}`;
  $('inbox').innerHTML = r.moves.map((m, i) => `
    <article class="ask" data-i="${i}">
      <h2>${did(m)} ${PLAIN[m.channel]}</h2>
      <p class="amount">From ${usd(m.from)} a day to <b>${usd(m.to)} a day</b></p>
      <p>${whyText(m)} The agent was ${esc((SURE[m.sure] ?? m.sure).toLowerCase())}.</p>
      <p class="try">If this were your shop, what would you do?</p>
      <div class="actions"><button class="button" data-say="yes">Approve it</button><button class="button quiet" data-say="no">Leave it alone</button></div>
      <p class="answer" aria-live="polite"></p>
    </article>`).join('');
  $('inbox').insertAdjacentHTML('beforeend', storyHtml(r));
  $('inbox').addEventListener('click', e => {
    const b = e.target.closest('[data-say]'); if (!b) return;
    const card = b.closest('.ask'), good = r.moves[card.dataset.i].grade.right, yes = b.dataset.say === 'yes';
    for (const x of card.querySelectorAll('[data-say]')) x.setAttribute('aria-pressed', x === b);
    card.querySelector('.answer').innerHTML = `<b>${yes === good ? 'Good call.' : 'The answer key disagrees.'}</b> ${good
      ? 'This ad really was getting worse, so the change was right.' : 'Nothing was really wrong here, so the change was a mistake.'}
      The agent had already made it, because this is a demo. <a href="#results">See why</a>`;
  });
  $('tip').innerHTML = D.model.reliable
    ? `${dot('ai_agent')}<span><b>About ${Math.round(100 * D.model.share)} of every 100 sales probably started with an AI assistant.</b> The clicks don't show it. <u>See where sales start</u></span>`
    : `${dot('ai_agent')}<span><b>Not enough to tell how many sales started with an AI assistant.</b> <u>See where sales start</u></span>`;
}

// ---- Blind spot: 100 dots, each [who got the credit, where it really started] ----
const DOTS = D.of_100.flatMap(([credit, truth, n]) => Array(n).fill([credit, truth]));
const google = v => DOTS.filter(d => d[v] === 'google_search').length;
const VIEWS = {
  clicks: { from: 'From the shop\'s own records, which credit the last click', color: DOTS.map(d => d[0]),
    say: () => `Google gets credit for ${google(0)} of them. AI assistants get none.` },
  model: { from: 'An estimate. The model never sees the right answer', color: modelDots(DOTS.map(d => d[0]), D.model.dots),
    say: n => `The model estimates that ${n.ai_agent} started with an AI assistant. It moves those off Google and "Unknown".` },
  truth: { from: 'The answer key. Only possible because this shop is made up', color: DOTS.map(d => d[1]),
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
  $('share-say').textContent = `${who}, clicks would credit the wrong place for ${wrong} of every 100 sales.`;
}
$('share').max = D.what_if.length - 1;
$('share').addEventListener('input', showShare);
showShare();

// ---- The model ----
{
  const M = D.model, U = M.use, n = x => x.toLocaleString('en-US'), back = x => '$' + x.toFixed(2);
  $('use-sub').textContent = U.practice
    ? `It was switched on after the six weeks under Decisions, so none of those decisions used it. This is its first use, in a practice run on data up to ${day(U.end)}. The first saved week follows with the next Monday run.`
    : `From week ${D.runs.at(-1).run}, on data up to ${day(U.end)}.`;
  const rose = Math.round(100 * (U.cost_change - 1));
  $('use').innerHTML = [
    ['Google looks very good', `By its own report, Google ads bring back ${back(U.google_return)} for every $1 spent.`],
    ['The model takes AI buyers out', `It estimates that ${Math.round(100 * U.part_of_google)} of every 100 sales credited to Google started with AI. Without them, Google brings back about ${back(U.google_return * (1 - U.part_of_google))}.`],
    ['It checks for a hidden problem', U.cost_change ? `Without AI buyers, Google's real cost per sale is ${rose >= 0 ? `up ${rose}%` : `down ${-rose}%`}. The warning rings at 40%.` : 'There weren\'t enough recent answers to compare costs this time.'],
  ].map(([b, t]) => `<li><b>${b}</b> ${t}</li>`).join('');
  $('use-end').textContent = U.google_moved ? 'So the agent changed the Google budget.' : 'So the agent left Google alone, for a better reason than "it looks good".';

  const bars = ([what, ai, other]) => `<div class="pair">${what}, out of 100
    <div><span>AI buyers</span><span><i style="--n:${ai};--c:var(--ai_agent)"></i>${ai}</span></div>
    <div><span>Everyone else</span><span><i style="--n:${other};--c:var(--direct)"></i>${other}</span></div></div>`;
  $('how').innerHTML = [
    ['Start with the sales AI could be hiding in', `${n(M.unclear)} sales here are recorded as Google or Unknown.`],
    ['Learn from the people who answered', `${n(M.answered)} of those buyers answered "How did you hear about us?" and ${n(M.said_ai)} of them named AI. The model compares how the two groups behaved on the website.${M.clues.map(bars).join('')}`],
    ['Score the people who skipped', `The other ${n(M.unclear - M.answered)} never answered, but their behavior is on record. Each gets a chance of having started with AI, based on who they act like.`],
    ['Adjust, add up, and check', M.reliable
      ? `It corrects for AI buyers skipping the survey more or less often than others, then adds up the chances. Its estimate is ${n(M.people)} sales. The answer key says ${n(M.true_people)}.`
      : `This week it said "I can't answer": ${esc(M.reasons.join('; '))}.`],
  ].map(([b, t]) => `<li><b>${b}</b><div>${t}</div></li>`).join('');
  $('survey-enough').textContent = (M.reliable ? `In this shop, counting survey answers alone gives ${n(M.survey_people)} sales, already close to the true ${n(M.true_people)}. ` : '')
    + 'Across 20 shops like this one, the two were equally close. The model earns its place when AI buyers skip the survey more: there, its warning caught 39 of 40 problem shops, against 26 for the survey.';
}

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
    const c = g.credit;
    return `By last click, it had dropped from ${g.credited_per_week[0]} sales a week to ${g.credited_per_week[1]}. By the answer key, it was steady: ${g.real_per_week[0]} a week before, ${g.real_per_week[1]} now. Many of its buyers clicked something else last, usually Google.</p>
      <p>The agent did compare other ways to share credit. Last click gave it ${c.last_click} of every 100 sales, the most generous way gave it ${c.highest}, and the answer key says ${c.true}. That's why it made a small cut and not a big one. But those comparisons cover the whole period, so they couldn't show that the recent drop wasn't real.`;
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
      ? `By the answer key, that cut was right. Each sale really cost ${usd(m.grade.real_cost[1])} in ads, up from ${usd(m.grade.real_cost[0])} at the start. The agent saw that the cost had stopped rising and the ad still earned more than its target, so it asked for a test.`
      : `By the answer key, that cut was a mistake. Each sale really cost about ${usd(m.grade.real_cost[1])} in ads the whole time.`)).join('')
      + (quiet ? `<li><span class="mark off">– Same</span><div><strong>Google: left alone both times</strong><p>The model's warning stayed quiet in all ${again.length} weeks, so it didn't change any budget. It did show the agent that Google still earns well above its target without the AI buyers.</p></div></li>` : '');
    $('versus-box').hidden = false;
  }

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
  $('rule-up').textContent = `It can't raise an ad's budget by more than ${M.max_increase} in one week.`;
  $('rule-bar').textContent = `An ad is worth keeping if it brings back at least $${Number(M.target).toFixed(2)} for every $1 spent. You could set your own number.`;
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
      ['A check of your ads every week', checks, checks ? `It would watch ${list(ads)}.` : ads.length ? 'It needs your sales to know what each ad brings in.' : 'It needs at least one place where you advertise.'],
      ['Fairer credit for each ad', checks && has('visits'), !checks ? 'It needs the weekly check first.' : has('visits') ? 'It would compare what buyers clicked first, last and in between.' : 'Without website visits, only the last click counts.'],
      ['An estimate of sales that started with AI', has('orders') && has('visits') && has('survey') && monthly > 0 && months <= 24,
        !has('orders') || !has('visits') || !has('survey') ? 'It needs your sales, website visits and the "How did you hear about us?" question.'
          : monthly > 0 ? `It needs at least 500 survey answers it can learn from. At ${monthly.toLocaleString('en-US')} sales a month, that would take ${wait(months)}, if your buyers answer as often as this made-up shop's.` : 'Enter your sales a month to see how long it would take.'],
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
    const name = location.hash.slice(1), id = OLD[name] ?? name;
    const now = screens.find(s => s.id === id) ?? screens[0];
    for (const s of screens) s.hidden = s !== now;
    document.body.dataset.screen = now.id;
    for (const a of document.querySelectorAll('.side nav a')) {
      const on = a.hash === '#' + now.id;
      if (on) { a.setAttribute('aria-current', 'page'); a.parentNode.scrollLeft = a.offsetLeft - 60; } else a.removeAttribute('aria-current');
    }
    const h1 = now.querySelector('h1');
    document.title = now === screens[0] ? 'Ad Spend Agent' : `${h1.textContent} | Ad Spend Agent`;
    if (!moved) return;
    scrollTo(0, 0);
    h1.tabIndex = -1; h1.focus({ preventScroll: true });
  }
  addEventListener('hashchange', () => go(true));
  go(false);
}
}
