const guest = localStorage.getItem('visitor') || crypto.randomUUID();
localStorage.setItem('visitor', guest);
const headers = {
  'X-Visitor': guest,
};
const money = (n) => '₹' + n.toLocaleString('en-IN');
let seats = {},
  chosen = [],
  hold,
  skew = 0,
  busy = false,
  key,
  lastState = '',
  revision = 0;

function draw() {
  const selected = hold ? hold.seats : chosen;
  $('map').replaceChildren();
  for (const row of 'ABCDEF') {
    const line = node('div', '', 'line');
    line.append(node('span', row));
    for (let i = 1; i <= 12; i++) {
      if (i === 7) line.append(node('span'));
      const id = row + i,
        seat = seats[id],
        active = selected.includes(id);
      const b = node('button', String(i), active ? 'selected' : seat.status);
      b.disabled = !!hold || busy || seat.status !== 'free';
      b.setAttribute('aria-pressed', active);
      b.title = id + ' · ' + money(seat.price_inr) + ' · ' + seat.status;
      b.setAttribute('aria-label', b.title);
      b.onclick = () => {
        announce();
        if (!active && chosen.length >= 4) return announce('Choose up to four seats.');
        chosen = active ? chosen.filter((x) => x !== id) : [...chosen, id];
        key = null;
        draw();
        $('map')
          .querySelector('[aria-label^="' + id + ' ·"]')
          .focus({
            preventScroll: true,
          });
      };
      line.append(b);
    }
    line.append(node('span', row));
    $('map').append(line);
  }
  $('count').textContent =
    Object.values(seats).filter((x) => x.status === 'free').length + ' of 72 seats available';
  $('summary').replaceChildren();
  if (!selected.length) $('summary').append(node('p', 'Pick a seat on the map to get started.'));
  for (const id of selected) {
    const line = node('div', '', 'between');
    line.append(node('span', 'Seat ' + id, 'badge'), node('strong', money(seats[id].price_inr)));
    $('summary').append(line);
  }
  $('price').textContent = money(selected.reduce((n, id) => n + seats[id].price_inr, 0));
  $('reserve').disabled = busy || !selected.length;
  $('reserve').textContent = hold ? 'Confirm booking' : 'Hold seats';
  $('release').hidden = $('timer').hidden = !hold;
  $('release').disabled = busy;
  tick();
}

function tick() {
  if (!hold) return;
  const sec = Math.max(0, hold.expires_at - Math.floor((Date.now() + skew) / 1000));
  $('timer').textContent = Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0');
  if (sec === 0 && !busy) {
    hold = null;
    announce('Your hold expired. Select seats again.');
    sync().catch((e) => announce(e.message));
  }
}
async function sync() {
  const version = ++revision;
  const [map, own] = await Promise.all([api('seats'), api('mine', undefined, headers)]);
  if (version !== revision) return;
  seats = map;
  skew = own.server_time * 1000 - Date.now();
  hold = own.reservations.find((x) => x.status === 'held');
  if (hold) chosen = [];
  if (chosen.some((id) => seats[id].status !== 'free')) {
    key = null;
    announce('A selected seat is no longer available. Check your selection.');
  }
  chosen = chosen.filter((x) => seats[x].status === 'free');
  $('receipts').replaceChildren();
  for (const r of own.reservations.filter((x) => x.status === 'booked')) {
    const receipt = node('div', '', 'panel between');
    receipt.append(
      node('strong', 'Confirmed · ' + r.seats.join(', ')),
      node('span', money(r.total_inr)),
      node('small', 'Reference ' + r.id.slice(0, 8).toUpperCase()),
    );
    $('receipts').append(receipt);
  }
  draw();
}
async function send(action) {
  revision++;
  busy = true;
  announce();
  draw();
  try {
    if (hold) await api('holds/' + hold.id + '/' + action, {}, headers);
    else {
      key ||= crypto.randomUUID();
      await api(
        'holds',
        {
          seats: chosen,
          request_id: key,
        },
        headers,
      );
    }
    chosen = [];
    key = null;
  } catch (e) {
    announce(e.message);
  } finally {
    busy = false;
    await sync().catch((e) => {
      announce(e.message);
      draw();
    });
  }
}
$('reserve').onclick = () => send('confirm');
$('release').onclick = () => send('release');
setInterval(tick, 500);
watch('stream', (map) => {
  const v = JSON.stringify(map);
  if (v !== lastState && !busy) sync().catch((e) => announce(e.message));
  lastState = v;
});
