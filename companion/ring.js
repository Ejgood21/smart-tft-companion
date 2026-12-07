"use strict";

// Positions use normalized capture coordinates. Undo the ring's perspective
// before measuring angles, then put it back when drawing the motion.
const CarouselMotion = (() => {
  const center = [.5, .48], axes = [.26, .29];
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const angle = row => Math.atan2((row.y - center[1]) / axes[1], (row.x - center[0]) / axes[0]);
  const radius = row => Math.hypot((row.x - center[0]) / axes[0], (row.y - center[1]) / axes[1]);
  const delta = (a, b) => Math.atan2(Math.sin(a - b), Math.cos(a - b));
  const rotate = (row, radians) => ({ x: center[0] + radius(row) * axes[0] * Math.cos(angle(row) + radians),
    y: center[1] + radius(row) * axes[1] * Math.sin(angle(row) + radians) });

  class Tracker {
    constructor() { this.reset(); }

    reset() {
      this.rows = [];
      this.taken = [];
      this.sample = null;
      this.speed = 0;
      this.nextId = 0;
    }

    position(row, now) {
      const elapsed = Math.min(.65, Math.max(0, (now - row.localTime) / 1000));
      const predicted = rotate(row, elapsed * this.speed);
      const correction = Math.max(0, 1 - elapsed / .15);
      return {x: predicted.x + correction * row.dx, y: predicted.y + correction * row.dy};
    }

    read(candidates, sample, now, ageMs = 0) {
      if (this.sample !== null && sample <= this.sample) return this.rows;
      const elapsed = sample - this.sample;
      this.sample = sample;
      // Pair same-item icons by distance to their predicted location. The
      // stable ID distinguishes duplicate components in one carousel.
      this.taken = this.taken.filter(row => candidates.some(c => c.itemId === row.itemId && distance(row, c) < .065));
      const available = candidates.filter(row => !this.taken.some(c => c.itemId === row.itemId && distance(row, c) < .065));
      const pairs = [];
      const claimed = new Set();
      for (const old of this.rows) {
        const predicted = rotate(old.observation, this.speed * Math.min(elapsed, .65));
        const matches = available.filter(row => row.itemId === old.itemId && !claimed.has(row));
        matches.sort((a, b) => distance(predicted, a) - distance(predicted, b));
        if (!matches.length) continue;
        const row = matches[0];
        claimed.add(row);
        pairs.push({old, row, speed: delta(angle(row), angle(old.observation)) / elapsed});
      }
      const moving = pairs.filter(p => elapsed >= .07 && elapsed <= .85 && Math.abs(p.speed) >= .16 && Math.abs(p.speed) <= 3
        && Math.abs(radius(p.old.observation) - radius(p.row)) < .14).map(p => p.speed).sort((a, b) => a - b);
      const middle = moving[Math.floor(moving.length / 2)];
      const inFormation = moving.filter(speed => Math.abs(speed - middle) < .4).length >= 2;
      const departing = new Set();
      const previousPositions = new Map();
      for (const pair of pairs) {
        previousPositions.set(pair.row, this.position(pair.old, now));
        if (inFormation && (distance(pair.old.observation, pair.row) < .009 || Math.abs(radius(pair.old.observation) - radius(pair.row)) > .22)) {
          departing.add(pair.row);
          this.taken.push(pair.row);
        }
      }
      if (inFormation) this.speed = middle;
      const existing = new Map(pairs.map(({old, row}) => [row, old.id]));
      this.rows = available.filter(row => !departing.has(row)).map(row => {
        const adjusted = rotate(row, this.speed * Math.min(.45, ageMs / 1000));
        const previous = previousPositions.get(row) ?? adjusted;
        return {...row, ...adjusted, observation: row, id: existing.has(row) ? existing.get(row) : ++this.nextId, localTime: now,
          dx: previous.x - adjusted.x, dy: previous.y - adjusted.y};
      });
      return this.rows;
    }
  }

  return Tracker;
})();

if (typeof module !== "undefined") module.exports = CarouselMotion;
