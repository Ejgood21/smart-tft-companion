const assert = require('node:assert/strict');
const {advise, badge, PLACEHOLDER} = require('../companion/item_advisor.js');

const EMBLEM = 'DA_Arcanist19_Emblem';
const ITEM = 'DA_Artifact_InfinityForce';
const UNUSED = 'DA_KDA19_Emblem';
const BASE = ['DA_RabadonsDeathcap', 'DA_SpearOfShojin'];
const guide = (id, tier, units) => ({id, tier, title: id, finalComp: units.map(apiName => ({apiName, items: BASE}))});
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
  local: [build(ITEM, 'A'), build(ITEM, 'B', 999), build(ITEM, 'C'), build(ITEM, 'D'), build(PLACEHOLDER)],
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
assert.deepEqual(inGoal.alternatives.map(row => row.build.tier), ['A', 'B', 'C', 'D']);
assert.deepEqual(lookups, ['local', 'local2']);

results.local = [build(PLACEHOLDER)];
results.local2 = [];
const alternative = advise(ITEM, goal, ranked, false, read, known);
assert.deepEqual(alternative, {status: 'no-holder'});
const emblem = advise(EMBLEM, goal, ranked, true, read, known);
assert.equal(emblem.comp, pivot);
assert.equal(emblem.build.unit, 'carrier');
assert.deepEqual(emblem.build.items, [EMBLEM, ...BASE]);
assert.equal(advise(UNUSED, goal, ranked, true, read, known).build.tier, 'B');
assert.equal(advise(UNUSED, goal, ranked, false, read, known).status, 'no-holder');
results.local = [build(ITEM, 'B', 999)];
const strongerElsewhere = advise(ITEM, goal, ranked, false, read, known);
assert.equal(strongerElsewhere.comp, goal);
assert.equal(strongerElsewhere.build.tier, 'B');
assert.deepEqual(strongerElsewhere.alternatives, []);
for (const tier of 'SABCD') {
  assert.match(badge(tier), new RegExp(`<b>${tier}</b>${'SA'.includes(tier) ? 'Recommended' : 'Below threshold'}`));
}
assert.equal(advise(ITEM, goal, ranked, false, unit => unit === 'other' ? {status: 'loading'} : read(unit), known).build.tier, 'B');
assert.equal(advise('no matching item', goal, ranked, false, unit => unit === 'local' ? {status: 'unavailable'} : read(unit), known).status, 'unavailable');
const RAGEBLADE = 'DA_GuinsoosRageblade';
const luckyKayle = {
  id: 'lucky-kayle', title: 'Lucky Kayle', tier: 'A',
  mainChampion: {apiName: 'DA_Kayle19'},
  finalComp: [
    {apiName: 'DA_Olaf19', stars: 1, items: []},
    {apiName: 'DA_Kayle19', items: ['DA_JeweledGauntlet', 'DA_StrikersFlail', 'DA_RedBuff']},
  ],
  earlyComp: [{apiName: 'DA_Poppy19', items: ['DA_SunfireCape']}],
};
const luckyKnown = {
  units: new Set(['DA_Olaf19', 'DA_Kayle19', 'DA_Poppy19']),
  items: new Set([RAGEBLADE, ...BASE]),
};
const luckyBuilds = {
  DA_Olaf19: [{...build(RAGEBLADE, 'S', 1002), avg: 4.45}],
  DA_Kayle19: [build(RAGEBLADE, 'A', 430)],
  DA_Poppy19: [],
};
const luckyLookups = [];
const luckyRead = unit => {
  luckyLookups.push(unit);
  return {status: 'ready', builds: luckyBuilds[unit]};
};
const luckyAdvice = stage => advise(RAGEBLADE, luckyKayle, ranked, false, luckyRead, luckyKnown, stage);
const matchingKayle = luckyAdvice('4-2');
assert.equal(matchingKayle.build.unit, 'DA_Kayle19');
assert.deepEqual(luckyLookups, ['DA_Kayle19']);

luckyBuilds.DA_Kayle19 = [];
assert.deepEqual(luckyAdvice(), {status: 'carry', unit: 'DA_Kayle19'});
assert.deepEqual(advise(RAGEBLADE, {...luckyKayle, mainChampion: undefined}, ranked, false, luckyRead, luckyKnown),
  {status: 'no-holder'});
luckyBuilds.DA_Poppy19 = [build(RAGEBLADE)];
assert.equal(luckyAdvice('2-5').build.unit, 'DA_Poppy19');
assert.deepEqual(luckyAdvice('4-2'), {status: 'carry', unit: 'DA_Kayle19'});
assert.ok(!luckyLookups.includes('DA_Olaf19'));
console.log('Item advice passed for exact matches, all five tiers, and the S/A recommendation threshold.');
