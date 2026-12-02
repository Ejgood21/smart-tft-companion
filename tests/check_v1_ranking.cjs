/* Regenerate the shared-input ranking fixture with gaming-hub's actual CompFinder. */
"use strict";
const path = require("node:path");
const root = path.resolve(process.argv[2]);
const createCompFinder = require(path.join(root, "apps/tft/src/comp-finder.js"));
const academyTier = require(path.join(root, "apps/tft/src/tiers.js"));
const { rows } = require("./fixtures/decision_catalog.json");
const { items } = require("./fixtures/item_bench_catalog.json");
const key = "DA_18_FOURcing";
const byId = Object.fromEntries(items.map(item => [item.apiName, {
  ...item, id: item.apiName, recipe: item.composition ?? [],
}]));
const components = items.filter(item => item.type === "components").map(item => byId[item.apiName]);
const champions = [["DA_19_Ahri", "Ahri", 4], ["DA_Annie19", "Annie", 2], ["DA_Zeri19", "Zeri", 5]]
  .map(([apiName, name, cost]) => ({ apiName, name, cost, traits: [] }));
const guides = rows.map(row => ({
  id: row.id, title: row.name, tier: row.tier, style: row.style, mainChampion: { apiName: row.carry },
  mainAugment: ["rock", "hero"].includes(row.id) ? { apiName: key } : null,
  finalComp: [{ apiName: row.carry, items: row.items, stars: 1 }],
  gate: row.gate ? { type: "augment", id: row.gate } : null,
}));
const Academy = {
  snapshot: { champions, items, guides, augments: [{ apiName: key, name: "FOURcing", description: "Gain a random 4-cost champion." }] },
  build: guide => ({ entries: guide.finalComp[0].items.map(item => ({ item, champion: guide.mainChampion.apiName })), missing: [] }),
  isCurrent: () => true,
  normalizeName: text => text.toLowerCase(),
  itemInfo: id => byId[id],
  itemMap: new Map(items.map(item => [item.apiName, item.apiName])),
  gate: guide => guide.gate,
};
const finder = createCompFinder({
  Academy, byId, DATA: { components, items }, componentOrder: components.map(item => item.id), academyTier,
});
const cases = [
  { owned: {}, held: [] },
  { owned: { DA_Component_NeedlesslyLargeRod: 2 }, held: [] },
  { owned: { DA_Component_BFSword: 1, DA_Component_TearOfTheGoddess: 1 }, held: [] },
  { owned: {}, held: [key] },
];
const result = cases.map(({ owned, held }) => ({
  owned, held,
  ranked: finder.ranked({ owned, queue: [], chosenAugments: held }, { allowSparse: true })
    .filter(row => !row.blocked).map(row => [row.guide.id, row.fitScore, row.tierBonus, row.effectiveScore]),
}));
console.log(JSON.stringify(result, null, 2));
