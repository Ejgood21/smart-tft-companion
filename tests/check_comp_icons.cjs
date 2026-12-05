const assert = require('node:assert/strict');
const {render} = require('../companion/comp_icons.js');
const {guides} = require('./fixtures/academy_comp_icons.json');

const border = html => html.match(/--comp-border:(#[0-9a-f]{6})/)[1];
const status = html => html.match(/class="comp-sticker"[^>]*aria-label="([^"]+)"/)?.[1] ?? null;
const features = html => Array.from(html.matchAll(/class="comp-feature comp-hex"[^>]*><img src="([^"]+)"/g), match => match[1]);

for (const guide of guides) {
  const icon = render(guide);
  assert.equal(border(icon), guide.border, guide.title);
  assert.equal(status(icon), guide.status, guide.title);
  assert.deepEqual(features(icon), guide.secondary, guide.title);
  assert.ok(icon.includes(`/champion-icons/${guide.mainChampion.apiName}`), guide.title);
}

const canonical = {
  '1-Cost Reroll': '#acacac',
  '2-Cost Reroll': '#22c55e',
  '3-Cost Reroll': '#0090ff',
  '4-Cost Fast 8': '#a855f7',
  'Fast 9': '#eab308',
};
for (const [style, color] of Object.entries(canonical)) {
  assert.equal(border(render({style})), color, style);
}
for (const style of [undefined, '', 'New style']) {
  assert.equal(border(render({style, mainChampion: {cost: 5}})), '#c0c0c0');
}

assert.match(render({sticker: 1}), /<span aria-hidden="true">\+<\/span>/);
assert.match(render({sticker: 2}), /comp-trend up/);
assert.match(render({sticker: 3}), /comp-trend down/);
for (const [sticker, letter] of [[9, 'A'], [10, 'B'], [11, 'C']]) {
  assert.match(render({sticker}), new RegExp(`<span aria-hidden="true">${letter}</span>`));
}
assert.equal(status(render({sticker: 99})), null);
assert.deepEqual(features(render({mainAugment: {apiName: 'disabled', disabled: true}, augments: [{apiName: 'other'}]})), []);
assert.deepEqual(features(render({mainAugment: {apiName: 'key'}, mainItem: {apiName: 'emblem'}})),
  ['/augment-icons/key', '/item-icons/emblem']);
console.log(`Academy comp icon signals matched ${guides.length} live cards.`);
