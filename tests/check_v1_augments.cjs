/* Validate the stored parity cases against gaming-hub's actual advisor and fit rules. */
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const src = path.join(path.resolve(process.argv[2]), "apps/tft/src");
const createAdvisor = require(path.join(src, "augment-advisor.js"));
const createFit = require(path.join(src, "augment-fit.js"));
const createTracker = require(path.join(src, "tracker.js"));
const { augments, cases } = require("./fixtures/v1_augments.json");
const { guides: rows, champions } = require("./fixtures/carousel_parity.json");
const { items: rawItems } = require("./fixtures/item_bench_catalog.json");
const items = rawItems.map(item => ({ ...item, id: item.apiName, recipe: item.composition ?? [] }));
const DATA = { items, components: items.filter(item => item.type === "components") };
const byId = Object.fromEntries(items.map(item => [item.id, item]));
const guides = rows.map(row => ({ ...row, style: row.style, mainChampion: {apiName: row.main},
  mainAugment: {apiName: row.augment}, augments: [{apiName: row.id === "fast" ? "implants" : "workshop"}] }));
const options = augments.map(row => ({apiName: row.id, ids: [row.id], name: row.name, description: row.text, tier: row.rarity, stages: ["2-1"]}));
const Academy = {
  snapshot: {champions, guides}, currentGuide: plan => guides.find(row => row.id === plan.id),
  normalizeName: text => text.normalize("NFKD").toLowerCase().replace(/[^a-z0-9+]/g, ""),
};
// These cases pin a guide and supply its actual pending targets to the advisor.
const CompFinder = {
  augmentFit: createFit({Academy, DATA, byId}), heldAugments: plan => plan.held,
  augment: id => options.find(row => row.apiName === id), augmentOptions: () => options,
  ranked: () => [],
};
const advisor = createAdvisor({Academy, CompFinder, DATA, Tracker: createTracker({})});
for (const row of cases) {
  const guide = guides.find(guide => guide.id === row.comp);
  const targets = row.targets ?? guide.finalComp.flatMap(unit => unit.items);
  const queue = [...targets.map(item => ({item, done:false})), ...(row.completed ?? []).map(item => ({item, done:true}))];
  const result = advisor.compare({id: row.comp, owned: row.owned ?? {}, queue, held: row.held ?? [],
    tempo: row.urgent ? "urgent" : undefined}, {round: 0, ids: row.offers, seen: row.seen ?? []});
  const actions = row.offers.map((id, slot) => {
    const offer = result.rows.find(offer => offer.slot === slot);
    if (!id || !offer || offer.invalid || offer.offRound) return "unread";
    if (["take", "lean"].includes(result.action) && result.best.slot === slot) return "take";
    return result.rerolls.some(row => row.slot === slot) ? "reroll" : "skip";
  });
  assert.deepEqual(actions, row.actions, row.label);
}
console.log(`${cases.length} v1 augment verdicts matched the reference fixture`);
