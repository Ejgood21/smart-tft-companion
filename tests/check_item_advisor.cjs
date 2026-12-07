const assert = require('node:assert/strict');
const {advise, noUse, PLACEHOLDER} = require('../companion/item_advisor.js');

const EMBLEM = 'DA_Arcanist19_Emblem';
const ITEM = 'DA_Artifact_InfinityForce';
const UNUSED = 'DA_KDA19_Emblem';
const BASE = ['DA_RabadonsDeathcap', 'DA_SpearOfShojin'];
const guide = (id, tier, units) => ({id, tier, title: id, finalComp: units.map(apiName => ({apiName}))});
const goal = guide('Goal', 'B', ['local', 'local2']);
const regular = guide('Strongest fit', 'A', ['other']);
const pivot = guide('Recommended pivot', 'S', ['carrier', 'backup']);
const lowerFit = guide('Lower fit', 'S', ['betterBuild']);
const ranked = [
  {guide: regular, fitScore: 80}, {guide: pivot, fitScore: 45},
  {guide: lowerFit, fitScore: 28}, {guide: goal, fitScore: 10},
];
const build = (item, tier = 'S', games = 91) => ({items: [item, ...BASE], games, tier, avg: 2.72});
const results = {
  local: [build(ITEM, 'A'), build(PLACEHOLDER)],
  local2: [build(ITEM, 'S', 46)],
  other: [build(ITEM, 'S', 130), build(EMBLEM), build(UNUSED, 'B')],
  carrier: [build(EMBLEM, 'S', 80)],
  backup: [build(EMBLEM, 'A', 140)],
  betterBuild: [build(EMBLEM, 'S', 260)],
};
const known = {units: new Set(Object.keys(results)), items: new Set([EMBLEM, ITEM, UNUSED, ...BASE])};
const read = unit => ({status: 'ready', builds: results[unit]});
const lookups = [];
const inGoal = advise(ITEM, goal, ranked, false, unit => { lookups.push(unit); return read(unit); }, known);
assert.equal(inGoal.comp, goal);
assert.equal(inGoal.build.unit, 'local2');
assert.deepEqual(lookups, ['local', 'local2']);

results.local = [build(PLACEHOLDER)];
results.local2 = [];
const alternative = advise(ITEM, goal, ranked, false, read, known);
assert.equal(alternative.comp, regular);
assert.equal(alternative.build.unit, 'other');
const emblem = advise(EMBLEM, goal, ranked, true, read, known);
assert.equal(emblem.comp, pivot);
assert.equal(emblem.build.unit, 'carrier');
assert.deepEqual(emblem.build.items, [EMBLEM, ...BASE]);
assert.equal(advise(UNUSED, goal, ranked, true, read, known).status, 'unused');
assert.equal(advise(UNUSED, goal, ranked, false, read, known).status, 'unused');
assert.equal(noUse('K/DA Emblem', true), 'No S/A build uses K/DA Emblem yet this patch.');
assert.equal(noUse('Forbidden Idol', false), 'No S/A build uses Forbidden Idol.');
assert.equal(advise(UNUSED, goal, ranked, false, unit => unit === 'local' ? {status: 'unavailable'} : read(unit), known).status, 'unavailable');
console.log('Item advice passed for exact S/A matches, goal preference, emblem pivots, and no-use verdicts.');
