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
const expected = at('rod', 2.36 + .18);
const actual = ring.position(nextRod, 900);
assert.ok(Math.hypot(actual.x - expected.x, actual.y - expected.y) < .0001);
assert.deepEqual(ring.read([at('tear', .18), at('rod', 2.54), at('bow', 4.54)], 10.9, 900).map(row => row.itemId),
  ['rod', 'bow'], 'The stationary icon cannot come back while still on screen');

ring.reset();
ring.read(frame(0), 11, 0);
ring.read(frame(.18), 11.3, 300);
const departure = ring.read([at('tear', .36, 1.4), ...frame(.36).slice(1)], 11.6, 600);
assert.deepEqual(departure.map(row => row.itemId), ['rod', 'bow'], 'An icon leaving formation also drops in one poll');
console.log('Carousel tracking passed for rotation, visual continuity, and taken items.');
