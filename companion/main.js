"use strict";

const el = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, character => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[character]);
const content = new Map();

function put(id, markup) {
  if (content.get(id) === markup) return;
  content.set(id, markup);
  el(id).innerHTML = markup;
}

function text(id, value) {
  if (el(id).textContent !== String(value)) el(id).textContent = value;
}

function icon(id, kind = "item", name = "", owned = false) {
  return id ? `<img class="icon${owned ? " owned" : ""}" src="/${kind}-icons/${encodeURIComponent(id)}" alt="" title="${esc(name)}">`
    : '<span class="icon blank" aria-hidden="true"></span>';
}

document.addEventListener("error", event => {
  if (event.target.matches?.("img.icon")) {
    const blank = document.createElement("span");
    blank.className = "icon blank";
    blank.title = event.target.title;
    event.target.replaceWith(blank);
  }
}, true);

function tier(value) {
  return value ? `<span class="tier" data-tier="${esc(value)}">${esc(value)}</span>` : "";
}

const components = [
  ["BFSword", "B.F. Sword"], ["RecurveBow", "Recurve Bow"], ["NeedlesslyLargeRod", "Needlessly Large Rod"],
  ["TearOfTheGoddess", "Tear of the Goddess"], ["ChainVest", "Chain Vest"], ["NegatronCloak", "Negatron Cloak"],
  ["GiantsBelt", "Giant's Belt"], ["SparringGloves", "Sparring Gloves"], ["Spatula", "Spatula"], ["FryingPan", "Frying Pan"],
];

const shorten = {
  BFSword: "B.F. Sword", RecurveBow: "Bow", NeedlesslyLargeRod: "Rod", TearOfTheGoddess: "Tear",
  ChainVest: "Vest", NegatronCloak: "Cloak", GiantsBelt: "Belt", SparringGloves: "Gloves",
};
const calls = { take: "TAKE", reroll: "REROLL", skip: "SKIP", buy: "BUY", ignore: "Ignore", unaffordable: "Unaffordable" };
const claim = row => row?.driver?.startsWith("Academy tier") ? "" : row?.driver ?? "";
const placeholder = "&mdash;";
const componentIcon = (id, name, owned = false) => icon(id, "component", name, owned);
const slots = (length, values, project) => Array.from({ length }, (_, i) => project(values[i], i)).join("");

let hold = {};
let exploring = false;
let saving = false;
let state;
let options;
let pivotQueue = [];

function resetIfNeeded(snapshot) {
  const patch = snapshot.inputs?.patch;
  if ((hold.match !== undefined && hold.match !== snapshot.match) || (patch && hold.patch && patch !== hold.patch)) {
    hold = {};
    exploring = false;
    if (el("pivot-dialog").open) el("pivot-dialog").close();
  }
  hold.match = snapshot.match;
  if (patch) hold.patch = patch;
}

function render(snapshot) {
  if (!snapshot) return;
  state = snapshot;
  resetIfNeeded(snapshot);
  const { game, fields, augment, shop, itemBench: bench, compRecommendation: advice, carousel } = snapshot;
  const verified = augment.dataStatus === "live";
  const stage = fields.stage.fresh ? game?.stage : null;

  for (const field of ["gold", "hp", "level", "stage", "xp"]) {
    // Keep the last rendered game frame through the gap before the next OCR result.
    const candidate = ["capturing", "fixture"].includes(snapshot.capture) ? game?.[field] : null;
    text("hud-" + field, candidate ?? "?");
  }

  const nextOptions = verified ? augment.comps : options ?? [];
  if (JSON.stringify(nextOptions) !== JSON.stringify(options)) {
    options = nextOptions;
    put("comp-select", '<option value="">Any comp</option>' +
      options.map(comp => `<option value="${esc(comp.id)}">${esc(comp.name)} · ${esc(comp.tier)}</option>`).join(""));
  }
  const pinned = snapshot.plan ?? (!verified ? hold.plan : null);
  if (hold.plan?.id !== pinned?.id) {
    exploring = false;
    hold.plan = pinned;
    hold.alternative = null;
    hold.pinnedRank = null;
    hold.priority = [];
    hold.crafts = [];
    if (el("pivot-dialog").open) el("pivot-dialog").close();
  }
  if (!saving) el("comp-select").value = pinned?.id ?? "";
  const activePlan = Boolean(pinned && !exploring);
  el("pin-plan").hidden = !activePlan;
  el("build-queue").hidden = !activePlan;
  el("explore").hidden = activePlan;
  el("explore-mode").hidden = !pinned;
  text("explore-mode", activePlan ? "Explore builds" : "Back to plan");
  text("app-title", activePlan ? pinned.name : "Carousel");
  if (advice.status === "ready" && advice.pinned) hold.pinnedRank = advice.pinned.rank;
  put("comp-fit", pinned ? tier(pinned.tier) + (hold.pinnedRank ?
    ` <small class="${advice.status === "ready" ? "" : "quiet-claim"}">Rank #${hold.pinnedRank}</small>` : "") : "");

  if (advice.top?.length) hold.top = advice.top;
  const ranked = advice.top?.length ? advice.top : hold.top ?? [];
  put("comp-suggestions", slots(3, ranked, (row, index) =>
    `<article class="comp-suggestion">
      <span class="finder-rank">${row ? esc(row.rank ?? index + 1) : ""}</span>
      ${icon(row?.carryId, "champion")}
      <div><div class="finder-titleline"><h3>${row ? esc(row.name) : placeholder}</h3>${tier(row?.tier)}</div>
        <div class="finder-fit ${advice.top?.length ? "" : "quiet-claim"}">${esc(claim(row))}</div></div>
      <button type="button" ${row && verified ? `data-comp="${esc(row.id)}"` : "disabled"}>Choose</button>
    </article>`));

  if (pinned) {
    const alternative = advice.alternative ?? hold.alternative;
    hold.alternative = alternative;
    put("alternative", alternative ? `${tier(alternative.tier)} <strong>${esc(alternative.name)}</strong>
      <small class="${advice.alternative ? "" : "quiet-claim"}">${esc(alternative.outlook ?? claim(alternative))}</small>
      <button type="button" ${verified ? `data-comp="${esc(alternative.id)}"` : "disabled"}>Choose</button>` : placeholder);
    pivotQueue = pinned.queue;
    const next = pivotQueue[0];
    put("next-build", `<span class="next-build-label">Next item</span>
      ${next ? `${icon(next.id, "item", next.name)}<div><strong>${esc(next.name)}</strong>
        <small>${next.holder ? "For " + esc(next.holder) : ""}</small></div>
        <span class="next-build-status">${bench.fresh && verified && next.ready ? "Ready to make" : ""}</span>` :
        '<strong>Queue complete</strong>'}`);
    put("queue", pivotQueue.map((item, index) => `<article class="qcard">
      ${icon(item.id, "item", item.name)}<div class="itemtitle"><h3>${esc(item.name)}</h3><small>${esc(item.holder)}</small></div>
      <div class="ingredients">${item.parts.map(part => componentIcon(part.id, part.name, bench.fresh && part.owned)).join("")}</div>
      <small>${verified && bench.fresh && item.ready ? "Ready to make" : ""}</small>
      <button type="button" data-pivot="${index}" ${!verified || !item.pivots.length ? "disabled" : ""}>Pivot</button>
    </article>`).join(""));
  }

  renderAugments(augment, stage, verified);
  renderShop(shop, verified);
  renderBench(bench, verified);
  renderCarousel(carousel, stage, verified);
  const tempo = advice.tempo.action !== "unavailable";
  if (tempo) text("tempo", advice.tempo.text);
  el("tempo").classList.toggle("quiet-claim", !tempo);
}

function renderAugments(augment, stage, verified) {
  const shown = verified && augment.offers.length > 0;
  if (shown) {
    hold.offers = augment.offers;
    hold.offerStage = augment.stage;
  } else if (stage && stage !== hold.offerStage) {
    hold.offers = [];
  }
  put("augment-offers", slots(3, hold.offers ?? [], (row) => {
    const action = shown && row?.name ? row.action : "";
    const named = (row?.comps ?? []).map(comp => `${esc(comp.name)} ${tier(comp.tier)}`).join(" · ");
    return `<article class="offer" data-call="${esc(action)}">
      <h4>${row?.name ? esc(row.name) : placeholder}
        <span class="${shown ? "" : "quiet-claim"}">${tier(row?.tier)}</span></h4>
      <div class="call">${esc(calls[action])}</div>
      <p class="${shown ? "" : "quiet-claim"}">${named}</p>
      <small class="${shown ? "" : "quiet-claim"}">${row?.name ? esc(row.reason.match(/.+?[.!](?: |$)|.+$/)?.[0]) : ""}</small>
    </article>`;
  }));
}

function renderShop(shop, verified) {
  hold.shop ??= [];
  put("shop-slots", slots(5, shop.slots, (slot, index) => {
    if (slot?.fresh) hold.shop[index] = slot;
    const known = hold.shop[index];
    const action = verified && slot?.fresh && calls[slot.action] ? slot.action : "";
    return `<article class="shop-card" data-call="${esc(action)}">
      <h4>${known ? esc(known.name) : placeholder}</h4><small>${known ? esc(known.cost) + " gold" : ""}</small>
      <div class="call">${esc(calls[action])}${action ? " " + tier(shop.comp?.tier) : ""}</div>
    </article>`;
  }));
}

function renderBench(bench, verified) {
  if (bench.fresh) hold.bench = bench.components;
  const counts = Object.fromEntries((hold.bench ?? []).map(component => [component.id, component.count]));
  put("bench", components.map(([key, name]) => {
    const id = "DA_Component_" + key;
    const count = counts[id];
    return `<div class="benchitem${count && bench.fresh ? " has" : ""}">
      ${componentIcon(id, name)}<strong>${esc(name)}</strong><b>${count ? "×" + count : "&nbsp;"}</b>
    </div>`;
  }).join(""));
  const ready = verified && bench.suggestionStatus === "ready";
  if (ready) hold.crafts = bench.suggestions;
  put("craftable", (hold.crafts ?? []).map(item =>
    `<span class="${ready ? "" : "quiet-claim"}">${icon(item.id, "item", item.name)}${esc(item.name)}${item.count > 1 ? " ×" + item.count : ""}</span>`).join(""));
}

function renderCarousel(carousel, stage, verified) {
  if (carousel.priority.length && (carousel.priorityBasis !== "guide-order" ||
      !hold.priority?.length || hold.priorityComp !== carousel.comp?.id)) {
    hold.priority = carousel.priority;
    hold.priorityComp = carousel.comp?.id;
  }
  put("shopping", slots(Math.max(8, hold.priority?.length ?? 0), hold.priority ?? [], (row, index) =>
    `<div class="need"><span class="pick-rank">${row ? index + 1 : ""}</span>${row ? componentIcon(row.id, row.name) : ""}
      <div class="needname">${row ? esc(shorten[row.id.replace("DA_Component_", "")] ?? row.name) : placeholder}
      ${verified && carousel.priorityBasis === "observed-components" && row?.needed ? `<b class="component-shortage">×${row.needed}</b>` : ""}</div></div>`));
  if (carousel.candidates.length) {
    hold.positions = carousel.candidates;
    hold.positionStage = carousel.stage ?? stage;
  } else if (stage && hold.positionStage && stage !== hold.positionStage) {
    hold.positions = [];
  }
  const pick = verified ? carousel.pick : null;
  text("carousel-pick", pick ? "Take " + pick.item : "");
  put("carousel-map", (hold.positions ?? []).map(row => {
    const active = pick?.slot === row.slot;
    const x = Math.min(98, Math.max(2, 100 * row.x));
    const y = Math.min(98, Math.max(2, 100 * row.y));
    return `<i class="${active ? "pick" : ""}" style="left:${x}%;top:${y}%" title="${esc(row.item)}"></i>`;
  }).join(""));
}

async function select(id) {
  if (saving) return;
  saving = true;
  try {
    const response = await fetch("/comp", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }),
      signal: AbortSignal.timeout(1800),
    });
    if (!response.ok && state) el("comp-select").value = state.plan?.id ?? "";
    if (response.ok) exploring = false;
  } catch {
    if (state) el("comp-select").value = state.plan?.id ?? "";
  } finally {
    saving = false;
  }
}

el("comp-select").addEventListener("change", event => select(event.target.value || null));
el("explore-mode").addEventListener("click", () => {
  exploring = !exploring;
  render(state);
});
document.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (button?.dataset.comp) select(button.dataset.comp);
  if (button?.dataset.pivot !== undefined) {
    const item = pivotQueue[Number(button.dataset.pivot)];
    if (!item?.pivots.length) return;
    text("pivot-title", "Pivot " + item.name);
    put("pivot-results", item.pivots.map(pivot => `<article class="pivot-option">
      ${icon(pivot.id, "item", pivot.name)}<strong>${esc(pivot.name)}</strong>
      <span class="ingredients">${pivot.parts.map(part => componentIcon(part.id, part.name)).join("")}</span>
      <small>${pivot.craftable ? "Ready to make · " : ""}${esc(pivot.reason)}</small></article>`).join(""));
    el("pivot-dialog").showModal();
  }
});

async function refresh() {
  try {
    const response = await fetch("/state", { signal: AbortSignal.timeout(1800) });
    if (response.ok) render(await response.json());
  } catch {
    // Keep the existing view during a missed poll.
  } finally {
    setTimeout(refresh, 400);
  }
}
refresh();
