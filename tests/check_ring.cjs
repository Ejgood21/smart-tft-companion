const assert = require('node:assert/strict');
const Ring = require('../companion/ring.js');
const ring = new Ring();

const at = (itemId, angle, radius = 1) => ({itemId, x: .5 + .26 * radius * Math.cos(angle), y: .48 + .29 * radius * Math.sin(angle)});
const frame = offset => [at('tear', offset), at('rod', 2 + offset), at('bow', 4 + offset)];
ring.read(frame(0), 10, 0);
const moving = ring.read(frame(.18), 10.3, 300);
assert.ok(Math.abs(ring.speed - .6) < .0001, 'Observed carousel speed');
const rod = moving.find(row => row.itemId === 'rod');
const before = ring.position(rod, 600);
const next = ring.read([at('tear', .18), at('rod', 2.36), at('bow', 4.36)], 10.6, 600);
assert.deepEqual(next.map(row => row.itemId), ['rod', 'bow'], 'A stationary Tear drops on the next 300 ms poll');
const nextRod = next.find(row => row.itemId === 'rod');
assert.equal(nextRod.id, rod.id);
assert.deepEqual(ring.position(nextRod, 600), before, 'New observation does not jump');
const expected = at('rod', 2.36 + .6 * 1.2);
const actual = ring.position(nextRod, 1800);
assert.ok(Math.hypot(actual.x - expected.x, actual.y - expected.y) < .0001);
assert.deepEqual(ring.read([at('tear', .18), at('rod', 2.54), at('bow', 4.54)], 10.9, 900).map(row => row.itemId),
  ['rod', 'bow'], 'The stationary icon cannot come back while still on screen');

ring.reset();
ring.read(frame(0), 11, 0);
ring.read(frame(.18), 11.3, 300);
const departure = ring.read([at('tear', .36, 1.4), ...frame(.36).slice(1)], 11.6, 600);
assert.deepEqual(departure.map(row => row.itemId), ['rod', 'bow'], 'An icon leaving formation also drops in one poll');
const {samples} = require('./fixtures/carousel_motion.json');
const receive = sample => sample.sampleMs + sample.ageMs;
const span = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const findRod = rows => rows.find(row => row.itemId === 'DA_Component_NeedlesslyLargeRod');
const replay = sample => ring.read(sample.candidates, sample.sampleMs / 1000, receive(sample), sample.ageMs);

ring.reset();
for (const sample of samples.slice(0, 3)) replay(sample);
const oldRod = findRod(ring.rows);
const gapEnd = receive(samples[3]);
const ahead = receive(samples[2]);
const steady = span(ring.position(oldRod, ahead + 500), ring.position(oldRod, ahead + 516));
const late = span(ring.position(oldRod, gapEnd - 216), ring.position(oldRod, gapEnd - 200));
assert.ok(late > .001, 'Rotation continues past 650 ms during a recorded capture gap');
const last = ring.position(oldRod, gapEnd);
const approach = ring.position(oldRod, gapEnd - 16);
const recovered = findRod(replay(samples[3]));
assert.equal(recovered.id, oldRod.id);
assert.ok(span(ring.position(recovered, gapEnd), last) < 1e-10, 'No position step on sample arrival');
const first = ring.position(recovered, gapEnd + 16);
assert.ok(Math.hypot(first.x - 2 * last.x + approach.x, first.y - 2 * last.y + approach.y) < .0004,
  'Velocity continues smoothly at sample arrival');
const catchup = Math.max(...Array.from({length: 38}, (_, i) =>
  span(ring.position(recovered, gapEnd + 16 * i), ring.position(recovered, gapEnd + 16 * (i + 1)))));
assert.ok(catchup < steady * 1.5, 'Sample recovery stays within the normal rotation pace');

const afterTake = replay(samples[4]);
assert.equal(afterTake.length, 3, 'An absent component disappears on the next read');
assert.equal(findRod(afterTake).id, oldRod.id, 'A surviving item keeps its identity');
console.log('Carousel tracking passed for sample gaps, continuous motion, and taken items.');
