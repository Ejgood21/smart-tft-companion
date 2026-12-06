"use strict";

// Positions use normalized capture coordinates. Undo the ring's perspective
// before measuring angles, then put it back when drawing the motion.
const CarouselMotion = (() => {
  const center = [.5, .48], axes = [.26, .29];
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const angle = row => Math.atan2((row.y - center[1]) / axes[1], (row.x - center[0]) / axes[0]);
  const radius = row => Math.hypot((row.x - center[0]) / axes[0], (row.y - center[1]) / axes[1]);
  const delta = (a, b) => Math.atan2(Math.sin(a - b), Math.cos(a - b));
  const project = (phase, scale) => ({
    x: center[0] + scale * axes[0] * Math.cos(phase),
    y: center[1] + scale * axes[1] * Math.sin(phase),
  });
  const rotate = (row, radians) => project(angle(row) + radians, radius(row));

  // A cubic correction starts at the last rendered position and velocity,
  // and ends at the new trajectory with zero correction velocity.
  function ease(offset, rate, elapsed, duration) {
    if (elapsed >= duration) return {offset: 0, rate: 0};
    const progress = elapsed / duration;
    const remaining = 1 - progress;
    return {
      offset: remaining ** 2 * ((1 + 2 * progress) * offset + elapsed * rate),
      rate: remaining * ((1 - 3 * progress) * rate - 6 * progress * offset / duration),
    };
  }

  class Tracker {
    constructor() { this.reset(); }

    reset() {
      this.rows = [];
      this.taken = [];
      this.sample = null;
      this.speed = 0;
      this.nextId = 0;
    }

    pose(row, now) {
      const elapsed = Math.max(0, (now - row.localTime) / 1000);
      const phase = ease(row.phaseOffset, row.angularOffset, elapsed, row.duration);
      const scale = ease(row.scaleOffset, row.radialOffset, elapsed, row.duration);
      return {
        phase: row.phase + elapsed * row.speed + phase.offset,
        speed: row.speed + phase.rate,
        scale: row.scale + scale.offset,
        radialSpeed: scale.rate,
      };
    }

    position(row, now) {
      const {phase, scale} = this.pose(row, now);
      return project(phase, scale);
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
        const predicted = rotate(old.observation, this.speed * elapsed);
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
      const previousPoses = new Map();
      for (const pair of pairs) {
        previousPoses.set(pair.row, this.pose(pair.old, now));
        if (inFormation && (distance(pair.old.observation, pair.row) < .009 || Math.abs(radius(pair.old.observation) - radius(pair.row)) > .22)) {
          departing.add(pair.row);
          this.taken.push(pair.row);
        }
      }
      if (inFormation) this.speed = middle;
      const existing = new Map(pairs.map(({old, row}) => [row, old.id]));
      this.rows = available.filter(row => !departing.has(row)).map(row => {
        const previous = previousPoses.get(row);
        const phase = angle(row) + this.speed * Math.min(.85, Math.max(0, ageMs / 1000));
        const scale = radius(row);
        const phaseOffset = previous ? delta(previous.phase, phase) : 0;
        // Stretch larger corrections so they cannot overpower normal rotation.
        const duration = Math.max(.42, 3 * Math.abs(phaseOffset) / Math.max(.16, Math.abs(this.speed)));
        return {
          ...row, observation: row, id: existing.get(row) ?? ++this.nextId, localTime: now,
          phase: previous ? previous.phase - phaseOffset : phase, speed: this.speed, scale, duration,
          phaseOffset, angularOffset: previous ? previous.speed - this.speed : 0,
          scaleOffset: previous ? previous.scale - scale : 0, radialOffset: previous?.radialSpeed ?? 0,
        };
      });
      return this.rows;
    }
  }

  return Tracker;
})();

if (typeof module !== "undefined") module.exports = CarouselMotion;
