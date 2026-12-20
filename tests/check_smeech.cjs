const assert = require("node:assert/strict");
const {rank, groups, dropReason} = require("../companion/smeech.js");

const names = ["Arcanist", "Bodyguard", "Classical"];
const traits = names.map(name => ({id: name.toLowerCase(), apiName: name, name, breakpoints: [2, 4]}));
const emblems = names.map(name => ({apiName: name + "Emblem", name: name + " Emblem", trait: name, type: "emblems", recommendedChampions: [],
  apiNames: new Set([name + "Emblem"])}));
const champion = (apiName, natives = []) => ({apiName, name: apiName, cost: 4, traits: [], traitKeys: [],
  traitContributions: Object.fromEntries(natives.map(trait => [trait, 1]))});
const champions = [champion("Natural", names), ...["Carry", "Tank", "Support", "No-item"].map(name => champion(name))];
const [arc, body, klass] = emblems;
const board = (built, omitted = []) => [
  {apiName: "Natural", items: []},
  ...["Carry", "Tank", "Support"].map((apiName, i) => ({apiName, items: omitted.includes(i) ? [] : ["Core", ...built.slice(i, i + 1)]})),
  {apiName: "No-item", items: []},
];
const comp = (id, tier, built, extra = {}) => ({id, title: id, tier, finalComp: board(built), ...extra});
const strong2 = comp("Strong two", "S", [arc.apiName, body.apiName]);
const strong3 = comp("Strong three", "A", emblems.map(item => item.apiName));
const weak3 = {...strong3, id: "Weak three", title: "Weak three", tier: "B"};
const unlocked = {...strong3, id: "Unlock", title: "Unlock", tier: "X", gate: {type: "emblem", id: klass.apiName}};
const academy = guides => ({
  live: true, snapshot: {guides, champions, traits, items: emblems},
  itemMap: new Map(), slotCost: () => 1, gate: guide => guide.gate,
  emblemHolders: (guide, item) => [
    ...guide.finalComp.filter(row => row.items.includes(item)).map(row => ({apiName: row.apiName, use: "final"})),
    ...(guide.altBuilds ?? []).filter(row => row.items.includes(item)).map(row => ({apiName: row.apiName, use: "alternate"})),
  ],
});

let ranked = rank(academy([strong2, strong3]), emblems);
assert.equal(groups(ranked)[0].row.guide.id, strong3.id, "A-tier all-three wins over S-tier two");
assert.equal(groups(ranked).find(group => group.label === "Best using 2").row.guide.id, strong2.id);
assert.deepEqual(groups(ranked)[0].row.used.map(row => [row.holder, row.breakpoint]), [["Carry", 2], ["Tank", 2], ["Support", 2]]);

ranked = rank(academy([strong2, weak3]), emblems);
assert.equal(groups(ranked)[0].row.guide.id, strong2.id, "S-tier two wins over B-tier all-three");
assert.match(dropReason(ranked[0], ranked), /Drop Classical Emblem — no S\/A fit/);
const strong1 = comp("Strong one", "A", [arc.apiName]);
assert.equal(groups(rank(academy([strong1, weak3]), emblems))[0].row.guide.id, strong1.id,
  "B-tier does not displace a confirmed S/A fit just by using more emblems");

ranked = rank(academy([strong2, unlocked]), emblems);
assert.equal(ranked[0].guide.id, unlocked.id);
assert.equal(ranked[0].tier, "A");
assert.ok(!rank(academy([unlocked]), [arc, body, arc]).length, "missing gate blocks the X guide");

const noItem = comp("Global support only", "S", [arc.apiName, body.apiName]);
const global = new Map([[klass.apiName, [{id: "No-item", samples: 9000}, {id: "Natural", samples: 1000}]]]);
ranked = rank(academy([noItem]), emblems, {meta: global});
assert.equal(ranked[0].used.length, 2, "global builds on a no-item unit or native trait do not count");
global.set(klass.apiName, [{id: "Support", samples: 500}]);
assert.equal(rank(academy([noItem]), emblems, {meta: global})[0].used[2].holder, "Support");
assert.equal(rank(academy([strong3]), [arc, body, arc])[0].used.length, 2, "surplus copies beyond a breakpoint do not count");

const forced = {...strong3, finalComp: board([]), altBuilds: [{apiName: "Carry", items: [arc.apiName]},
  {apiName: "Tank", items: [body.apiName]}, {apiName: "Support", items: [klass.apiName]}]};
forced.finalComp = forced.finalComp.map(row => row.items.length ? {...row, items: ["Core", "Second", "Third"]} : row);
assert.equal(rank(academy([forced, strong2]), emblems)[0].guide.id, strong2.id, "several displaced items can outweigh an extra emblem");
ranked = rank(academy([forced, {...strong2, tier: "A"}]), emblems);
assert.match(dropReason(ranked[0], ranked), /Drop Classical Emblem — the fuller fit replaces more guide items/);
assert.deepEqual(rank({...academy([strong3]), live: false}, emblems), []);
console.log("Smeech ranked confirmed breakpoints, legal holders, close fits, and emblem gates.");
