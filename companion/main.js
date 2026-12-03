"use strict";

window.smartTftCarousel = (() => {
  const el = id => document.getElementById(id);
  const renderCache = new Map();
  const calls = { take: "TAKE", reroll: "REROLL", skip: "SKIP", buy: "BUY", ignore: "Ignore", unaffordable: "Unaffordable" };
  const badgeFields = {
    gold: ["Gold", '<ellipse cx="8" cy="7" rx="5" ry="3"/><path d="M3 7v3c0 1.7 2.2 3 5 3s5-1.3 5-3V7"/>'],
    hp: ["HP", '<path d="M8 13 3 8a3 3 0 0 1 5-3 3 3 0 0 1 5 3Z"/>'],
    level: ["Level", '<path d="m3 9 5-5 5 5M3 13l5-5 5 5"/>'],
    stage: ["Round", '<rect x="3" y="4" width="10" height="9" rx="2"/><path d="M5 2v4m6-4v4M3 8h10"/>'],
    xp: ["XP", '<path d="m8 2 1.5 4.5L14 8 9.5 9.5 8 14 6.5 9.5 2 8l4.5-1.5Z"/>'],
  };
  let revision;
  let pendingCatalog;

  async function catalog(signal) {
    if (!pendingCatalog) pendingCatalog = fetch("/catalog", { signal: signal ?? AbortSignal.timeout(3000) }).then(async response => {
      const data = response.ok ? await response.json() : null;
      return data ? { data, revision: response.headers.get("ETag")?.replaceAll('"', "") } : null;
    }).catch(() => null).finally(() => { pendingCatalog = null; });
    return pendingCatalog;
  }

  function useCatalog(Academy, current) {
    if (!Academy.live || (current.revision && revision !== current.revision)) {
      Academy.useSnapshot(Academy.cleanSnapshot(current.data));
      revision = current.revision;
      Academy.revision++;
    }
    Academy.live = true;
  }

  async function refreshCatalog(Academy, { set, signal } = {}) {
    const current = await catalog(signal);
    if (!current || (set && set !== current.data.set)) {
      if (!current) Academy.live = false;
      return { updated: false };
    }
    useCatalog(Academy, current);
    return { updated: true };
  }

  function fetchMeta(url, options) {
    const source = new URL(url);
    const suffix = {
      "/tft-stat-api/unit_detail_overall": "overall",
      "/tft-stat-api/unit_detail_items": "items",
      "/tft-explorer-api/unit_items": "emblem",
    }[source.pathname];
    if (source.host !== "api-hc.metatft.com" || !suffix) throw new Error("Source unavailable");
    const id = source.searchParams.get(suffix === "emblem" ? "item" : "unit");
    return fetch(`/meta/${suffix}?id=${encodeURIComponent(id)}`, { signal: options?.signal });
  }

  function cleanOverrides(values) {
    const valid = new Set(["BFSword", "RecurveBow", "NeedlesslyLargeRod", "TearOfTheGoddess", "ChainVest",
      "NegatronCloak", "GiantsBelt", "SparringGloves", "Spatula", "FryingPan"]);
    return Object.fromEntries(Object.entries(values ?? {}).filter(([key, count]) =>
      valid.has(key) && Number.isInteger(count) && count >= 0 && count <= 99));
  }

  function put(id, markup) {
    if (renderCache.get(id) !== markup) {
      renderCache.set(id, markup);
      el(id).innerHTML = markup;
    }
  }

  function show(id, value) {
    if (el(id).textContent !== String(value)) el(id).textContent = value;
  }

  function attach(view) {
    const { Academy, DATA, byId, componentOrder, DecisionPlanner, AugmentAdvisor, Tracker, LootTracker, esc } = view;
    const hud = document.createElement("div");
    hud.className = "hud-badges";
    hud.setAttribute("aria-label", "Game HUD");
    hud.innerHTML = Object.entries(badgeFields).map(([field, [label, shape]]) => (
      `<div class="hud-badge" data-field="${field}" aria-label="${label}">
        <svg viewBox="0 0 16 16" aria-hidden="true">${shape}</svg><span>${label}</span><b id="hud-${field}">?</b></div>`
    )).join("");
    document.querySelector(".topright").prepend(hud);
    document.querySelector(".bench").append(el("capture-decisions").content.cloneNode(true));
    const ring = document.createElement("div");
    ring.id = "carousel-ring";
    ring.hidden = true;
    ring.innerHTML = '<p id="carousel-pick"></p><div id="carousel-map" aria-label="Carousel positions"></div>';
    document.querySelector(".shoppinglist").after(ring);

    let match;
    let captured = {};
    let bag = {};
    let autoAugments = {};
    let savedPlan = "";
    let posting = false;
    let heldOffers = [];
    let heldShop = [];
    let heldStage;
    let heldCrafts = [];
    let heldPositions = [];
    let positionStage;
    let lastDecisionKey;
    let craftKey;
    let planPriority = [];

    const componentId = key => "DA_Component_" + key;
    const short = id => id.replace(/^DA_Component_/, "");
    const icon = id => byId[id]?.icon ? `<img class="icon" src="${esc(byId[id].icon)}" alt="">` : "";
    const bank = state => ({ ...captured, ...state.enteredComponents });
    const idMap = () => new Map(Academy.snapshot.items.map(item => [Academy.itemMap.get(item.apiName), item.apiName]));
    const makePlan = () => {
      const state = view.getState();
      const items = idMap();
      const names = new Map(Academy.snapshot.champions.filter(champion => champion.cost >= 1 && champion.cost <= 5)
        .map(champion => [champion.name, champion.apiName]));
      const known = state.queue.filter(row => items.has(row.item));
      return {
        match, id: Academy.currentGuide(state)?.id ?? null,
        components: Object.fromEntries(Object.entries(state.enteredComponents ?? {}).map(([id, count]) => [componentId(id), count])),
        queue: known.filter(row => !row.done).slice(0, 128).map(row => [items.get(row.item), names.get(row.champion) ?? ""]),
        completed: known.filter(row => row.done).slice(0, 128).map(row => items.get(row.item)),
      };
    };

    async function syncPlan() {
      if (posting || match === undefined || !Academy.live) return;
      const body = JSON.stringify(makePlan());
      if (body === savedPlan) return;
      posting = true;
      try {
        const response = await fetch("/plan-context", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body, signal: AbortSignal.timeout(1800),
        });
        if (response.ok) savedPlan = body;
      } catch {
        // The next poll retries a plan that has not been acknowledged.
      } finally {
        posting = false;
      }
    }

    function mergeBank() {
      const state = view.getState();
      const next = bank(state);
      if (componentOrder.every(id => (state.owned[id] ?? 0) === (next[id] ?? 0))) return false;
      state.owned = next;
      LootTracker.ensure(state);
      return true;
    }

    function markEntered(state) {
      for (const id of componentOrder) {
        const card = document.querySelector(`#bench [data-action="gain"][data-id="${id}"]`)?.closest(".benchitem");
        if (!card) continue;
        card.querySelector(".bench-override")?.remove();
        if (!Object.hasOwn(state.enteredComponents ?? {}, id)) continue;
        card.insertAdjacentHTML("beforeend", `<div class="bench-override"><small>Entered</small>
          <button type="button" data-use-capture="${id}" aria-label="Use capture for ${esc(byId[id].name)}">Use capture</button></div>`);
      }
    }

    const originalRender = view.getRender();
    function draw() {
      mergeBank();
      originalRender();
      const state = view.getState();
      markEntered(state);
      lastDecisionKey = undefined;
      if (Academy.live) planPriority = DecisionPlanner.carousel(state);
      void syncPlan();
    }
    view.setRender(draw);

    const edit = view.getMutate();
    view.setMutate((action, message) => {
      edit(() => {
        const before = view.getState();
        const counts = { ...before.owned };
        action();
        const after = view.getState();
        if (!after.enteredComponents && after !== before && !after.queue.length && !Object.keys(after.owned).length) {
          captured = {};
          bag = {};
          autoAugments = {};
          after.enteredComponents = {};
          return;
        }
        after.enteredComponents ??= cleanOverrides(before.enteredComponents);
        for (const id of componentOrder) {
          if ((counts[id] ?? 0) !== (after.owned[id] ?? 0)) after.enteredComponents[id] = after.owned[id] ?? 0;
        }
      }, message);
    });
    el("app").addEventListener("click", event => {
      const id = event.target.closest("[data-use-capture]")?.dataset.useCapture;
      if (id) {
        edit(() => {
          const state = view.getState();
          delete state.enteredComponents[id];
          mergeBank();
        }, "Using captured count.");
      }
      if (event.target.closest('[data-action="undo"]')) queueMicrotask(() => { draw(); view.save(); });
    });

    function applyReadings(data) {
      let changed = false;
      const state = view.getState();
      if (data.itemBench.fresh) {
        const next = Object.fromEntries(data.itemBench.components.map(row => [short(row.id), row.count]));
        if (data.itemBench.status === "partial") Object.assign(captured, next);
        else captured = next;
        changed = mergeBank();
      }
      const nextBag = Object.fromEntries(Object.entries(data.inputs.carouselBag).map(([id, value]) => [short(id), value]));
      if (JSON.stringify(bag) !== JSON.stringify(nextBag)) {
        const history = LootTracker.ensure(state);
        for (const id of componentOrder) {
          history.counts[id] = (history.counts[id] ?? 0) - (bag[id] ?? 0) + (nextBag[id] ?? 0);
        }
        if (Object.keys(nextBag).length) history.complete = true;
        bag = nextBag;
        changed = true;
      }
      for (const { round, id } of data.inputs.held) {
        const index = AugmentAdvisor.stages.indexOf(round);
        if (index < 0) continue;
        state.chosenAugments ??= ["", "", ""];
        const original = AugmentAdvisor.slots(state)[index];
        if (original === id || (original && original !== autoAugments[index])) continue;
        state.chosenAugments[index] = id;
        if (index === 0) state.firstAugment = id;
        autoAugments[index] = id;
        changed = true;
      }
      return changed;
    }

    function renderAugments(data, current, state) {
      const offers = data.augment;
      const shown = current && offers.offers.length > 0;
      if (shown) {
        const round = AugmentAdvisor.stages.indexOf(offers.stage);
        const ids = data.inputs.offerIds;
        const comparison = ids.length && round >= 0 ? AugmentAdvisor.compare(state, { round, ids, seen: [] }) : null;
        heldOffers = offers.offers.map((row, slot) => {
          const fit = comparison?.rows.find(item => item.slot === slot);
          if (!fit || fit.invalid || fit.offRound) return row;
          const take = (comparison.action === "take" || comparison.action === "lean") && comparison.best?.slot === slot;
          const reroll = comparison.rerolls.find(item => item.slot === slot);
          const action = take ? "take" : reroll ? "reroll" : "skip";
          // A verified economic or health signal can break a rules-based tie.
          const hardSignal = !fit.academy && row.action === "take" && /\bat (?:level )?\d+ (?:HP|gold)|\bbelow the level\b/.test(row.reason);
          const tier = fit.academy === "featured" ? "S" : fit.academy ? "A" : fit.contextual ? "B" : row.tier;
          return hardSignal ? row : { ...row, tier, action, reason: reroll?.reason ?? fit.reasons[0]?.text ?? row.reason };
        });
        heldStage = offers.stage;
      } else if (data.fields.stage.fresh && data.game?.stage !== heldStage) {
        heldOffers = [];
      }
      put("capture-augments", Array.from({ length: 3 }, (_, slot) => {
        const row = heldOffers[slot];
        const action = shown && row?.name ? row.action : "";
        const names = row?.comps?.map(comp => `${esc(comp.name)} <span class="academy-tier tier-${esc(comp.tier)}">${esc(comp.tier)}</span>`).join(" · ");
        return `<article class="capture-card" data-call="${esc(action)}">
          <h4>${row?.name ? esc(row.name) : "—"}
            ${row?.tier ? `<span class="academy-tier tier-${esc(row.tier)} ${shown ? "" : "capture-quiet"}">${esc(row.tier)}</span>` : ""}</h4>
          <strong class="capture-call">${esc(calls[action] ?? "")}</strong>
          <p class="${shown ? "" : "capture-quiet"}">${names ?? ""}</p>
          <p class="${shown ? "" : "capture-quiet"}">${row?.name ? esc(row.reason) : ""}</p></article>`;
      }).join(""));
    }

    function renderShop(data, current, state) {
      const guide = Academy.currentGuide(state);
      const members = new Set(guide?.finalComp.map(unit => unit.apiName) ?? []);
      const gold = data.inputs.hud.gold;
      put("shop-slots", Array.from({ length: 5 }, (_, index) => {
        const slot = data.shop.slots[index];
        if (slot?.fresh) heldShop[index] = slot;
        const known = heldShop[index];
        let action = "";
        if (current && guide && slot?.fresh) {
          if (!members.has(data.inputs.shop[index]?.id)) action = "ignore";
          else if (gold !== null) action = gold >= slot.cost ? "buy" : "unaffordable";
        }
        return `<article class="capture-card" data-call="${action}"><h4>${known ? esc(known.name) : "—"}</h4>
          <p>${known ? esc(known.cost) + " gold" : ""}</p><strong class="capture-call">${esc(calls[action] ?? "")}
            ${action ? ` · ${esc(guide.tier)}` : ""}</strong></article>`;
      }).join(""));
    }

    function renderDecisions(data) {
      const state = view.getState();
      const current = Academy.live && data.augment.dataStatus === "live";
      const payload = [current, data.game, data.fields.stage.fresh, data.inputs.hud, data.augment.offers,
        data.shop.slots, data.inputs.shop, data.compRecommendation.tempo, data.carousel, data.itemBench.fresh];
      const key = JSON.stringify(payload);
      if (key === lastDecisionKey) return;
      lastDecisionKey = key;

      renderAugments(data, current, state);
      renderShop(data, current, state);
      const actual = data.capture === "capturing" || data.capture === "fixture";
      for (const field of Object.keys(badgeFields)) show("hud-" + field, (actual && data.game?.[field] != null) ? data.game[field] : "?");
      const tempo = current && data.compRecommendation.tempo.action !== "unavailable";
      if (tempo) show("tempo", data.compRecommendation.tempo.text);
      el("tempo").classList.toggle("capture-quiet", !tempo);

      const entered = state.enteredComponents ?? {};
      const evidence = data.itemBench.fresh || Object.keys(entered).length;
      const read = data.itemBench.fresh
        ? Object.fromEntries(data.itemBench.components.map(row => [short(row.id), row.count])) : {};
      // Held counts keep the Component rail stable without promoting an unread
      // slot into a new live craft or carousel call.
      const owned = { ...read, ...entered };
      const ready = current && Academy.currentGuide(state) && evidence;
      if (ready) {
        const next = JSON.stringify([state.queue, owned]);
        if (next !== craftKey) {
          craftKey = next;
          heldCrafts = [...new Set(state.queue.filter(q => !q.done && Tracker.canCraft(owned, byId[q.item])).map(q => q.item))];
        }
      }
      put("capture-craftable", heldCrafts.map(id => `<span class="${ready ? "" : "capture-quiet"}">${icon(id)}${esc(byId[id]?.name)}</span>`).join(""));
      if (current && data.carousel.candidates.length) {
        heldPositions = data.carousel.candidates;
        positionStage = data.carousel.stage;
      } else if (data.fields.stage.fresh && data.game?.stage !== positionStage) {
        heldPositions = [];
      }
      const active = current && evidence && data.carousel.candidates.length;
      const priority = active ? DecisionPlanner.carousel({ ...state, owned }) : planPriority;
      const pick = active ? priority.filter(row => row.count || row.discovery)
        .map(row => data.carousel.candidates.find(candidate => candidate.itemId === componentId(row.id))).find(Boolean) : null;
      ring.hidden = !heldPositions.length;
      show("carousel-pick", pick ? "Take " + pick.item : "");
      put("carousel-map", heldPositions.map(row => {
        const x = Math.min(98, Math.max(2, 100 * row.x));
        const y = Math.min(98, Math.max(2, 100 * row.y));
        return `<i class="${pick?.slot === row.slot ? "pick" : ""}" style="left:${x}%;top:${y}%" title="${esc(row.item)}"></i>`;
      }).join(""));
    }

    async function poll() {
      try {
        const response = await fetch("/state", { signal: AbortSignal.timeout(2000) });
        if (!response.ok) return;
        const next = await response.json();
        let redraw = false;
        if (match !== undefined && match !== next.match) {
          captured = {};
          bag = {};
          autoAugments = {};
          heldOffers = [];
          heldShop = [];
          heldCrafts = [];
          heldPositions = [];
          lastDecisionKey = undefined;
          view.setState({ queue: [], owned: {}, pins: [], enteredComponents: {} });
          view.getHistory().length = 0;
          view.save();
          redraw = true;
        }
        if (next.inputs.catalogRevision && (!Academy.live || next.inputs.catalogRevision !== revision)) {
          redraw = (await refreshCatalog(Academy)).updated || redraw;
        } else if (Academy.live && next.augment.dataStatus === "unavailable") {
          Academy.live = false;
          redraw = true;
        }
        if (match !== next.match) savedPlan = "";
        match = next.match;
        if (applyReadings(next) || redraw) draw();
        void syncPlan();
        renderDecisions(next);
      } catch {
        // Keep the last visible cards during a missed poll.
      } finally {
        setTimeout(poll, 400);
      }
    }
    draw();
    poll();
  }

  return { attach, catalog, cleanOverrides, fetchMeta, refreshCatalog, useCatalog };
})();
