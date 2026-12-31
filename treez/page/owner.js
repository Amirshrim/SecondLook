// The owner's page: what each customer filmed, the price from the table, and his decision.
{
const $ = (id) => document.getElementById(id);
const dollars = (n) => '$' + Number(n).toLocaleString('en-US');
const chosen = {}; // scan id -> which price he picked

// Makes an element. Text is always set as text, because notes come from the AI
function make(tag, text, parent, more = {}) {
  const el = Object.assign(document.createElement(tag), more);
  if (text !== undefined) el.textContent = text;
  parent?.append(el);
  return el;
}

async function ask(path, body) {
  const reply = await fetch(path, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (reply.status === 401) location.href = './'; // not logged in as the owner
  return reply.ok ? reply.json() : null;
}

function drawScan(scan, card) {
  card.replaceChildren();
  const head = make('div', undefined, card);
  make('h2', `${scan.thing === 'tree' ? 'Tree' : 'Plant'}, filmed at ${scan.time}`, head);
  make('p', `${scan.score} of 100 details collected`, head, { className: 'soft' });
  const list = make('div', undefined, card);
  const change = (answers, called = scan.utility_called) => ask(`scans/${scan.id}`, { answers, utility_called: called }).then((s) => s && drawScan(s, card));

  for (const name of scan.priced ? Object.keys(scan.choices) : Object.keys(scan.items)) {
    const item = scan.items[name], row = make('div', undefined, list, { className: 'row' + (scan.open.includes(name) ? ' open' : '') });
    if (item?.picture) make('img', undefined, row, { src: item.picture, alt: 'What the customer filmed' }); else make('i', '–', row);
    const side = make('div', undefined, row);
    make('b', scan.priced ? scan.labels[name] : scan.names[name], side);
    make('small', item?.note || (name === 'crane' ? 'Yours to decide' : 'Not filmed'), side, { dir: 'auto' });
    if (!scan.priced) continue;
    const pick = make('select', undefined, side);
    pick.setAttribute('aria-label', scan.labels[name]);
    if (!scan.answers[name]) make('option', 'Not answered', pick, { value: '' });
    for (const answer of scan.choices[name]) make('option', answer, pick, { value: answer });
    pick.value = scan.answers[name] || '';
    pick.onchange = () => pick.value && change({ [name]: pick.value });
    if (scan.warnings[name]) make('p', scan.warnings[name], side, { className: 'warn' });
    if (name === 'wires' && scan.answers.wires !== 'None') {
      const label = make('label', undefined, side, { className: 'check' });
      make('input', undefined, label, { type: 'checkbox', checked: scan.utility_called }).onchange = (e) => change({}, e.target.checked);
      label.append('I called the utility');
    }
  }
  if (scan.priced) drawPrices(scan, card);
}

function drawPrices(scan, card) {
  const options = make('div', undefined, card, { className: 'options' });
  const best = scan.options[Math.min(chosen[scan.id] || 0, scan.options.length - 1)];
  scan.options.forEach((option, i) => {
    const b = make('button', undefined, options, { className: 'option', type: 'button' });
    b.setAttribute('aria-pressed', option === best);
    b.append(option.with_crane ? 'With a crane' : scan.options.length > 1 ? 'Without a crane' : 'Calculated price');
    make('strong', dollars(option.price), b);
    make('small', `${option.hours} hours, ${option.days} ${option.days === 1 ? 'day' : 'days'}`, b);
    make('small', option.bring.length ? 'Bring: ' + option.bring.join(', ') : '', b);
    b.onclick = () => { chosen[scan.id] = i; drawScan(scan, card); };
  });
  const label = make('label', 'Your price', card), price = make('input', undefined, label, { type: 'number', min: 1, value: scan.approved || best.price });
  if (scan.open.length) make('p', 'Check on site first: ' + scan.open.map((name) => scan.labels[name].toLowerCase()).join(', '), card, { className: 'warn' });
  const go = make('button', scan.approved ? `Approved at ${dollars(scan.approved)} (demo, nothing was sent)` : 'Approve this price', card, { className: 'go', type: 'button', disabled: !!scan.open.length || !!scan.approved });
  go.onclick = async () => { const done = await ask(`scans/${scan.id}/approve`, { price: Math.round(price.value) }); if (done) drawScan(done, card); };
}

ask('scans').then((scans) => {
  if (!scans?.length) { $('intro').textContent = 'Nothing yet. Reload after a customer finishes filming.'; return; }
  for (const scan of scans) drawScan(scan, make('article', undefined, $('scans')));
});
}
