"use strict";

window.smartTftCarousel = (() => {
  const el = id => document.getElementById(id);
  const renderCache = new Map();
  const calls = { buy: "BUY", ignore: "Ignore", unaffordable: "Unaffordable" };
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
      if (!response.ok) return null;
      return { data, revision: response.headers.get("ETag")?.replaceAll('"', ""),
        status: response.headers.get("X-Catalog-Status") ?? (data ? "live" : "unavailable"),
        fetchedAt: response.headers.get("X-Catalog-Fetched-At") };
    }).catch(() => null).finally(() => { pendingCatalog = null; });
    return pendingCatalog;
  }

  function useCatalog(Academy, current) {
    const {data, status, fetchedAt} = current;
    const changed = revision !== current.revision || Academy.status !== status || Academy.fetchedAt !== fetchedAt;
    if (data && (revision !== current.revision || !Academy.isCurrent())) {
      Academy.useSnapshot(Academy.cleanSnapshot(data));
    } else if (!data && Academy.isCurrent()) {
      Academy.useBundled();
    }
    revision = current.revision;
    Academy.status = status;
    Academy.live = status === "live";
    Academy.fetchedAt = fetchedAt;
    if (changed) Academy.revision++;
    return changed;
  }

  async function refreshCatalog(Academy, { set, signal } = {}) {
    const current = await catalog(signal);
    if (!current) return { updated: false };
    const changed = useCatalog(Academy, current);
    return { changed, updated: Boolean(current.data && (!set || set === current.data.set)) };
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
    const strict = source.searchParams.get("permit_filter_adjustment") === "false" ? "&strict=1" : "";
    return fetch(`/meta/${suffix}?id=${encodeURIComponent(id)}${strict}`, { signal: options?.signal });
  }

  function cleanOverrides(values) {
    const valid = new Set(["BFSword", "RecurveBow", "NeedlesslyLargeRod", "TearOfTheGoddess", "ChainVest",
      "NegatronCloak", "GiantsBelt", "SparringGloves", "Spatula", "FryingPan"]);
    return Object.fromEntries(Object.entries(values ?? {}).filter(([key, count]) =>
      valid.has(key) && Number.isInteger(count) && count >= 0 && count <= 99));
  }

  function cleanCompleted(values) {
    return Array.isArray(values) ? [...new Set(values.filter(id => typeof id === "string" && /^\w{1,120}$/.test(id)))].slice(0, 128) : [];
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
    const { Academy, DATA, byId, componentOrder, CompFinder, CompPicker, DecisionPlanner, AugmentAdvisor, EmblemExplorer, Tracker, LootTracker, esc } = view;
    const seraphineReminder = el("seraphine-reminder");
    seraphineReminder.addEventListener("cancel", event => event.preventDefault());
    el("confirm-seraphine-reminder").addEventListener("click", () => {
      seraphineReminder.close();
      lastDecisionKey = undefined;
    });

    const hud = document.createElement("div");
    hud.className = "hud-badges";
    hud.setAttribute("aria-label", "Game HUD");
    hud.innerHTML = Object.entries(badgeFields).map(([field, [label, shape]]) => (
      `<div class="hud-badge" data-field="${field}" aria-label="${label}">
        <svg viewBox="0 0 16 16" aria-hidden="true">${shape}</svg><span>${label}</span><b id="hud-${field}">?</b></div>`
    )).join("");
    document.querySelector(".topright").prepend(hud);
    const actions = document.querySelector(".topright .actions");
    const smeechButton = document.createElement("button");
    smeechButton.type = "button";
    smeechButton.textContent = "Smeech";
    smeechButton.setAttribute("aria-haspopup", "dialog");
    actions.append(smeechButton);
    for (const [id, label, url] of [
      ["academy", "TFTAcademy", "https://tftacademy.com/tierlist/comps"],
      ["meta", "MetaTFT", "https://www.metatft.com"],
    ]) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.setAttribute("aria-haspopup", "dialog");
      button.addEventListener("click", () => window.MetaReference.openPage(url, label, "", id));
      actions.append(button);
    }
    const detectedComp = document.createElement("button");
    detectedComp.id = "academy-comp-suggestion";
    detectedComp.type = "button";
    detectedComp.hidden = true;
    el("comp-suggestions").before(detectedComp);
    document.querySelector(".bench").append(el("capture-decisions").content.cloneNode(true));
    const takenAugments = document.createElement("section");
    takenAugments.id = "taken-augments";
    takenAugments.setAttribute("aria-label", "Taken augments");
    takenAugments.hidden = true;
    document.querySelector(".workspace").before(takenAugments);
    document.querySelector(".workspace").before(el("academy-build-template").content.cloneNode(true));
    const buildPanel = el("academy-build");
    const augmentTooltip = el("academy-augment-tooltip");
    const tooltipDescription = el("academy-augment-tooltip-description");
    let tooltipTile;
    let tooltipFromHover = false;

    function closeAugmentTooltip() {
      if (augmentTooltip.matches(":popover-open")) augmentTooltip.hidePopover();
      tooltipTile = null;
    }

    function showAugmentTooltip(tile, fromHover) {
      tooltipFromHover = fromHover;
      if (tile === tooltipTile && augmentTooltip.matches(":popover-open")) return;
      tooltipTile = tile;
      const description = tile.getAttribute("aria-description") || "";
      show("academy-augment-tooltip-name", tile.querySelector(".academy-build-label").textContent);
      show(tooltipDescription.id, description);
      tooltipDescription.hidden = !description;
      if (!augmentTooltip.matches(":popover-open")) augmentTooltip.showPopover({source: tile});
      const box = tile.getBoundingClientRect();
      const {offsetWidth, offsetHeight} = augmentTooltip;
      const {clientWidth, clientHeight} = document.documentElement;
      const top = box.bottom + offsetHeight <= clientHeight - 8 ? box.bottom : box.top - offsetHeight;
      augmentTooltip.style.top = `${Math.max(8, top)}px`;
      augmentTooltip.style.left = `${Math.max(8, Math.min(box.left, clientWidth - offsetWidth - 8))}px`;
    }

    function openTileTooltip(event) {
      const tile = event.target.closest(".academy-build-augment");
      if (tile) showAugmentTooltip(tile, event.type === "pointermove");
    }
    // A popover can change the element under a stationary pointer.
    buildPanel.addEventListener("pointermove", event => {
      if (event.pointerType === "mouse") openTileTooltip(event);
    });
    buildPanel.addEventListener("pointerout", event => {
      if (tooltipFromHover && event.pointerType === "mouse" && tooltipTile?.contains(event.target)
          && !tooltipTile.contains(event.relatedTarget) && !augmentTooltip.contains(event.relatedTarget)) {
        closeAugmentTooltip();
      }
    });
    augmentTooltip.addEventListener("pointerleave", event => {
      if (tooltipFromHover && !tooltipTile?.contains(event.relatedTarget)) closeAugmentTooltip();
    });
    buildPanel.addEventListener("focusin", openTileTooltip);
    buildPanel.addEventListener("focusout", event => {
      if (event.target === tooltipTile) closeAugmentTooltip();
    });
    buildPanel.addEventListener("click", openTileTooltip);
    window.addEventListener("resize", closeAugmentTooltip);
    window.addEventListener("scroll", closeAugmentTooltip, {passive: true});
    buildPanel.addEventListener("error", event => {
      if (event.target.matches(".academy-build-augment img")) event.target.hidden = true;
    }, true);
    buildPanel.addEventListener("load", event => {
      if (event.target.matches(".academy-trait-badge img")) event.target.hidden = false;
    }, true);
    const itemAdvice = document.createElement("section");
    itemAdvice.id = "goal-item-advice";
    itemAdvice.setAttribute("aria-labelledby", "goal-item-title");
    itemAdvice.hidden = true;
    itemAdvice.innerHTML = '<h2 id="goal-item-title">Item advice</h2><div id="goal-item-cards"></div>';
    document.querySelector(".climb-plan").prepend(itemAdvice);
    const scan = document.createElement("div");
    scan.className = "item-scan";
    scan.innerHTML = '<button type="button" id="analyze-items">Analyze items now</button><p id="item-scan-note" role="status"></p>';
    el("owned-items-strip").prepend(scan);
    let itemScanId = null;
    const scanButton = el("analyze-items");
    scanButton.addEventListener("click", async () => {
      scanButton.disabled = true;
      show("item-scan-note", "Scanning the next game frame…");
      if (el("owned-empty")) el("owned-empty").hidden = true;
      try {
        const response = await fetch("/analyze-items", {method: "POST", signal: AbortSignal.timeout(2000)});
        if (!response.ok) throw new Error("Scan unavailable");
        itemScanId = (await response.json()).id;
      } catch {
        show("item-scan-note", "Couldn’t start the item scan.");
        scanButton.disabled = false;
      }
    });
    const ring = document.createElement("div");
    const motion = new CarouselMotion();
    ring.id = "carousel-ring";
    ring.hidden = true;
    ring.innerHTML = '<div id="carousel-pick" aria-live="polite"></div><div id="carousel-map" aria-label="Carousel positions"></div><div id="carousel-alternatives"></div>';
    document.querySelector(".shoppinglist").after(ring);
    const ringMap = el("carousel-map");
    const markers = new Map();

    let match;
    let captured = {};
    let bag = {};
    let autoAugments = {};
    let savedPlan = "";
    let posting = false;
    let resetting = false;
    let pinVersion = 0;
    let pendingSelection = view.getState().activeComp && view.getState().goalSource === "manual" ? "manual" : null;
    let heldShop = [];
    let heldCrafts = [];
    let heldRing;
    let animatingRing = false;
    let lastSnapshot;
    let positionStage;
    let lastDecisionKey;
    let craftKey;
    let boardInventory;
    let boardPriority = [];
    let boardPriorityGoal;
    let boardPriorityQueue;
    let boardKey;
    let choosingComp = false;

    const componentId = key => "DA_Component_" + key;
    const short = id => id.replace(/^DA_Component_/, "");
    const icon = id => byId[id]?.icon ? `<img class="icon" src="${esc(byId[id].icon)}" alt="${esc(byId[id].name)}" title="${esc(byId[id].name)}">` : "";
    const bank = state => ({ ...captured, ...state.enteredComponents });
    const idMap = () => new Map(Academy.snapshot.items.map(item => [Academy.itemMap.get(item.apiName), item.apiName]));
    const completedCounts = state => state.queue.reduce((counts, row) => {
      if (row.done) counts[row.item] = (counts[row.item] ?? 0) + 1;
      return counts;
    }, {});
    const enteredCompleted = state => new Set([...cleanCompleted(state.enteredCompleted), ...Object.keys(completedCounts(state))]);

    function selectPin(mode) {
      pendingSelection = mode;
      pinVersion++;
      savedPlan = "";
    }

    const makePlan = () => {
      const state = view.getState();
      const items = idMap();
      const names = new Map(Academy.snapshot.champions.filter(champion => champion.cost >= 1 && champion.cost <= 5)
        .map(champion => [champion.name, champion.apiName]));
      const known = state.queue.filter(row => items.has(row.item));
      return {
        match, id: Academy.currentGuide(state)?.id ?? null,
        selection: pendingSelection ?? "sync",
        components: Object.fromEntries(Object.entries(state.enteredComponents ?? {}).map(([id, count]) => [componentId(id), count])),
        componentPins: (state.pins ?? []).filter(id => componentOrder.includes(id)).map(componentId),
        queue: known.filter(row => !row.done).slice(0, 128).map(row => [items.get(row.item), names.get(row.champion) ?? ""]),
        completed: known.filter(row => row.done).slice(0, 128).map(row => items.get(row.item)),
        completedOverrides: [...enteredCompleted(state)].map(id => items.get(id)).filter(Boolean).slice(0, 128),
        enteredAugments: AugmentAdvisor.slots(state).map(id => id || null),
        urgent: state.tempo === "urgent",
      };
    };

    function observedCompleted(state) {
      const entered = enteredCompleted(state);
      return Object.entries(boardInventory?.observedCompleted ?? {}).flatMap(([api, count]) => {
        const item = Academy.itemMap.get(api);
        if (!item || entered.has(item)) return [];
        return Array.from({ length: count }, (_, n) => ({ uid: `board-${item}-${n}`, item, done: true, received: true }));
      });
    }

    const evaluateComp = CompFinder.evaluate;
    CompFinder.evaluate = function (state, guide) {
      const observed = choosingComp ? [] : observedCompleted(state);
      const fit = evaluateComp.call(this, observed.length ? { ...state, queue: [...state.queue, ...observed] } : state, guide);
      if (choosingComp || !boardInventory) return fit;
      const attached = { ...boardInventory.equippedComponents };
      const fitted = [];
      for (const entry of fit.remaining) {
        const candidate = byId[entry.item]?.recipe.find(id => attached[componentId(id)] > 0);
        if (candidate) {
          attached[componentId(candidate)]--;
          fitted.push(candidate);
        }
      }
      if (!fitted.length) return fit;
      const points = Math.min(12, fitted.length * 3);
      const names = [...new Set(fitted)].map(id => byId[id].name).join(", ");
      return { ...fit, fitScore: fit.fitScore + points, reasons: [...fit.reasons, { points, text: `${names} on board` }] };
    };
    const augmentSlots = state => AugmentAdvisor.slots(state).map((id, index) =>
      lastSnapshot?.augment.marks?.[AugmentAdvisor.stages[index]] || id || autoAugments[index] || "");
    const heldAugments = CompFinder.heldAugments;
    CompFinder.heldAugments = function (state) {
      const slots = augmentSlots(state);
      return heldAugments.call(this, {...state, firstAugment: slots[0], chosenAugments: slots});
    };
    const signalCount = CompFinder.signalCount;
    CompFinder.signalCount = function (state) {
      return signalCount.call(this, state) + observedCompleted(state).length
        + Object.values(boardInventory?.equippedComponents ?? {}).reduce((count, n) => count + n, 0);
    };
    const chooseComp = CompFinder.choose;
    CompFinder.choose = function (...args) {
      choosingComp = true;
      try { return chooseComp.apply(this, args); }
      finally { choosingComp = false; }
    };

    function queueKey(state) {
      const items = idMap();
      return JSON.stringify(state.queue.filter(row => !row.done && items.has(row.item)).map(row => items.get(row.item)));
    }

    const carouselOrder = DecisionPlanner.carousel;
    DecisionPlanner.carousel = function (state, ...args) {
      const goal = Academy.currentGuide(state);
      if (!goal) return [];
      const rows = carouselOrder.call(this, state, ...args);
      if (!boardPriority.length || boardPriorityGoal !== goal.id || boardPriorityQueue !== queueKey(state)) return rows;
      const byComponent = new Map(rows.map(row => [row.id, row]));
      return boardPriority.flatMap(observed => {
        const id = short(observed.id);
        const row = byComponent.get(id) ?? {id, count: 0};
        return byId[id] ? [{...row, count: observed.needed ?? row.count, oddsReason: observed.oddsReason}] : [];
      });
    };

    async function syncPlan() {
      if (resetting || posting || match === undefined || !Academy.isCurrent()) return;
      const plan = makePlan();
      const body = JSON.stringify(plan);
      if (body === savedPlan) return;
      const version = pinVersion;
      posting = true;
      try {
        const response = await fetch("/plan-context", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body, signal: AbortSignal.timeout(1800),
        });
        if (response.ok && version === pinVersion) {
          if (pendingSelection) selectPin(null);
          savedPlan = JSON.stringify({ ...plan, selection: "sync" });
        }
      } catch {
        // The next poll retries a plan that has not been acknowledged.
      } finally {
        posting = false;
      }
    }

    function applyPin(pin) {
      const state = view.getState();
      if (pin.id === (state.activeComp?.id ?? null)) {
        if (!state.activeComp || state.goalSource === pin.source) return false;
        state.goalSource = pin.source;
        view.save();
        return true;
      }
      if (pin.id) {
        try {
          CompFinder.choose(state, pin.id, { alreadyPinned: true });
        } catch {
          return false;
        }
        remindForSeraphine(state);
      } else if (state.goalSource !== "manual" || pin.source === "manual") {
        delete state.activeComp;
        state.queue = state.queue.filter(row => row.done);
        state.pivotIntents = {};
      } else {
        return false;
      }
      state.goalSource = pin.source;
      view.save();
      return true;
    }

    function remindForSeraphine(state) {
      const selected = state.activeComp;
      if (!selected) return;
      const stage = /^([1-9]\d*)-([1-9]\d*)$/.exec(lastSnapshot?.inputs.hud.stage ?? "");
      const phase = Number(stage?.[1]);
      const round = Number(stage?.[2]);
      if (phase > 2 || (phase === 2 && round > 4)) return;
      const guide = Academy.currentGuide(state) ?? Academy.guide(state);
      const containsSeraphine = guide?.finalComp?.some(({apiName}) => {
        if (/^(?:DA|TFT)(?:_?\d+)?_Seraphine(?:\d+)?(?:_|$)/i.test(apiName)) return true;
        const name = Academy.snapshot.champions.find(unit => unit.apiName === apiName)?.name;
        return name?.trim().toLowerCase() === "seraphine";
      });
      if (!containsSeraphine) return;
      // Team-code import finishes closing its dialogs before the reminder opens.
      queueMicrotask(() => {
        if (!resetting && view.getState().activeComp === selected && !seraphineReminder.open) {
          seraphineReminder.showModal();
        }
      });
    }

    function mergeBank() {
      const state = view.getState();
      const next = bank(state);
      if (componentOrder.every(id => (state.owned[id] ?? 0) === (next[id] ?? 0))) return false;
      state.owned = next;
      LootTracker.ensure(state);
      return true;
    }

    function drawOwnership() {
      const names = new Map(Academy.snapshot.items.map(item => [item.apiName, item.name]));
      const completed = new Map((boardInventory?.itemTotals ?? []).filter(row => !row.id.startsWith("DA_Component_")).map(row => [row.id, row.count]));
      for (const [item, count] of Object.entries(completedCounts(view.getState()))) {
        const id = Academy.itemInfo(item)?.apiName;
        if (id) completed.set(id, Math.max(count, completed.get(id) ?? 0));
      }
      const loose = Object.entries(boardInventory?.ownedStrip?.loose ?? {});
      const columns = [["loose", "Bench components", loose], ["equipped", "Completed items", [...completed]]];
      put("owned-items", columns.map(([place, label, entries]) => {
        const rows = entries.map(([id, count]) => {
          const item = place === "loose" ? short(id) : Academy.itemMap.get(id);
          const name = byId[item]?.name ?? names.get(id) ?? "Unknown item";
          return `<span class="owned-item" role="listitem" data-item="${esc(id)}" aria-label="${esc(name)} ×${count}" title="${esc(name)}">${icon(item)}<span>×${count}</span></span>`;
        });
        return `<div class="owned-column" data-place="${place}" role="list" aria-label="${label}">${rows.join("")}</div>`;
      }).join("") + (!loose.length && !completed.size ? '<p id="owned-empty">No items detected yet.</p>' : ''));
      const empty = el("owned-empty");
      if (empty) empty.hidden = Boolean(el("item-scan-note").textContent);
    }

    function drawDetectedComp() {
      const detected = Academy.isCurrent() && lastSnapshot?.academyOverlay;
      const guide = detected && Academy.snapshot.guides.find(row => row.id === detected.id);
      detectedComp.hidden = !guide || view.getState().activeComp?.id === guide.id;
      detectedComp.dataset.chooseComp = guide?.id ?? "";
      show(detectedComp.id, guide ? `Detected: ${guide.title}` : "");
    }

    function drawAcademyBuildHeader(guide, champions) {
      const difficulty = guide?.difficulty.trim();
      const difficultyLabel = difficulty ? difficulty[0].toUpperCase() + difficulty.slice(1).toLowerCase() : "";
      const style = [guide?.style, difficultyLabel && `(${difficultyLabel})`].filter(Boolean).join(" ");
      put("academy-build-title", esc(guide?.title ?? "Academy build")
        + (style ? `<span class="academy-build-style"> · ${esc(style)}</span>` : ""));

      const traits = new Map((Academy.snapshot.traits ?? []).flatMap(trait => [[trait.apiName, trait], [trait.id, trait]]));
      const emblems = new Map(Academy.snapshot.items.filter(item => item.type === "emblems")
        .map(item => [item.apiName, item.trait]));
      const byUnit = new Map();
      for (const unit of guide?.finalComp ?? []) {
        const champion = champions.get(unit.apiName);
        if (!champion) continue;
        const native = champion.traitContributions
          ? Object.entries(champion.traitContributions).filter(([, count]) => Number.isInteger(count) && count > 0).map(([key]) => key)
          : [...champion.traitKeys, ...champion.traits];
        const assigned = byUnit.get(unit.apiName) ?? new Set();
        for (const key of [...native, ...unit.items.map(id => emblems.get(id))]) {
          const trait = traits.get(key);
          if (trait) assigned.add(trait);
        }
        byUnit.set(unit.apiName, assigned);
      }
      const counts = new Map();
      for (const assigned of byUnit.values()) {
        for (const trait of assigned) counts.set(trait, (counts.get(trait) ?? 0) + 1);
      }
      const badges = [...counts].sort(([a, countA], [b, countB]) => countB - countA || a.name.localeCompare(b.name));
      el("academy-build-traits").hidden = !badges.length;
      put("academy-build-traits", badges.map(([trait, count]) => {
        const name = esc(trait.name);
        return `<span class="academy-trait-badge" role="img" aria-label="${name} ${count}" title="${name} ${count}">
          <img src="/trait-icons/${encodeURIComponent(trait.apiName)}" alt="" hidden>
          <span class="academy-trait-name">${name}</span><strong>${count}</strong>
        </span>`;
      }).join(""));
    }

    function drawAcademyBuild(guide, selected) {
      const champions = new Map(Academy.snapshot.champions.map(row => [row.apiName, row]));
      drawAcademyBuildHeader(guide, champions);
      if (!guide) {
        buildPanel.hidden = !selected;
        closeAugmentTooltip();
        if (selected) put("academy-build-content", "<p>Academy guide unavailable.</p>");
        return;
      }
      buildPanel.hidden = false;
      const typeLabel = {ITEMS: "Items", ECON: "Econ", COMBAT: "Combat", EMBLEM: "Emblem", HERO: "Hero"};
      const priority = (guide.augmentTypes ?? []).map(type => typeLabel[type]).filter(Boolean);
      const augments = new Map(Academy.snapshot.augments.map(row => [row.apiName, row]));
      const flexTags = unit => [unit.trait, ...(unit.predecessors ?? [])].filter(tag => /^TFT_Flex(?:_Lv\d+)?$/i.test(tag ?? ""));
      const suggested = (guide.augments ?? []).slice(0, 8).map(({apiName}) => {
        const augment = augments.get(apiName);
        const label = esc(augment?.name ?? apiName);
        const description = augment?.description?.trim();
        const src = `/augment-icons/${encodeURIComponent(apiName)}`;
        return `<button type="button" class="academy-build-augment"${description ? ` aria-description="${esc(description)}"` : ""}>
          <span class="academy-augment-art" aria-hidden="true"><span>◆</span><img src="${src}" alt=""></span>
          <span class="academy-build-label">${label}</span>
        </button>`;
      }).join("");
      const groups = [
        ["Early units", "early", guide.earlyComp ?? []],
        ["Flex units", "flex", [...(guide.levelUpUnits ?? []), ...(guide.altBuilds ?? []).filter(unit => flexTags(unit).length)]],
        ["Alt builds", "alternate", guide.altBuilds ?? []],
      ];
      const [early, flex, alternate] = groups.map(([heading, group, rows]) => {
        const cards = rows.filter(unit => champions.has(unit.apiName)).map(unit => {
          const level = flexTags(unit).map(tag => /_Lv(\d+)$/i.exec(tag)?.[1]).find(Boolean);
          const icons = unit.items.map(api => icon(api.startsWith("DA_Component_") ? short(api) : Academy.itemMap.get(api))).join("");
          const name = esc(champions.get(unit.apiName).name);
          const portrait = `<img class="academy-champion" src="/champion-icons/${encodeURIComponent(unit.apiName)}" alt="" title="${name}">`;
          return `<li>${portrait}<div class="academy-unit-details">
            <span class="academy-build-label">${name}</span>${level ? `<small>Lv. ${esc(level)}</small>` : ""}
            ${icons ? `<span class="academy-build-items">${icons}</span>` : ""}
          </div></li>`;
        }).join("");
        return cards ? `<section data-guide-group="${group}"><h3>${heading}</h3><ul>${cards}</ul></section>` : "";
      });
      const augmentTypes = priority.length ? `<p id="academy-augment-types" aria-label="Augment type order">${esc(priority.join(" › "))}</p>` : "";
      const augmentPanel = suggested || augmentTypes
        ? `<section data-guide-group="augments"><h3>Augments</h3><div class="academy-build-augments">${suggested}</div>${augmentTypes}</section>` : "";
      const unitPanel = early || flex ? `<div class="academy-build-roster">${early}${flex}</div>` : "";
      put("academy-build-content", augmentPanel || unitPanel || alternate
        ? `${augmentPanel}<div class="academy-build-units">${unitPanel}${alternate}</div>`
        : "<p>No build details supplied.</p>");
      if (tooltipTile && !tooltipTile.isConnected) closeAugmentTooltip();
    }

    function displayPlan(state) {
      const counts = new Map();
      for (const {item} of observedCompleted(state)) counts.set(item, (counts.get(item) ?? 0) + 1);
      if (!counts.size && !Object.keys(autoAugments).length && !Object.keys(lastSnapshot?.augment.marks ?? {}).length) return state;
      const queue = !counts.size ? state.queue : state.queue.filter(row => {
        const available = counts.get(row.item) ?? 0;
        if (row.done || !available) return true;
        counts.set(row.item, available - 1);
        return false;
      });
      const slots = augmentSlots(state);
      return {...state, queue, firstAugment: slots[0], chosenAugments: slots};
    }
    view.setDisplayPlan(displayPlan);

    function drawBoardItems(state) {
      const completed = el("completed");
      const entered = enteredCompleted(state);
      const manual = completedCounts(state);
      let total = Object.values(manual).reduce((sum, count) => sum + count, 0);
      completed.querySelectorAll(".observed-board-item").forEach(row => row.remove());
      const cards = [];
      for (const [place, counts] of [["on board", boardInventory?.displayBoardItems], ["on bench", boardInventory?.displayBenchItems]]) {
        for (const [api, count] of Object.entries(counts ?? {})) {
          const item = api.startsWith("DA_Component_") ? short(api) : Academy.itemMap.get(api);
          if (!item || !byId[item] || entered.has(item) || Object.hasOwn(state.enteredComponents ?? {}, item)) continue;
          if (!api.startsWith("DA_Component_")) total += count;
          const name = byId[item].name;
          cards.push(`<div class="completeitem observed-board-item" title="${esc(name)} ${place}" aria-label="${esc(name)} ×${count} ${place}">
            ${icon(item)}<small>×${count} ${place === "on board" ? "equipped" : place}</small></div>`);
        }
      }
      if (cards.length) {
        completed.insertAdjacentHTML("beforeend", cards.join(""));
        el("completed-strip").hidden = false;
      }
      show("completed-total", total);
    }

    const strictBuilds = ItemAdvisor.loader(view.fetchStrictBuilds, () => {
      renderItemAdvice();
      document.dispatchEvent(new Event("carousel-item-advice-updated"));
    });
    let adviceRows;
    function itemAdviceContext(state, guide) {
      const snapshot = Academy.snapshot;
      const items = new Map(snapshot.items.map(row => [row.apiName, row]));
      const units = new Map(snapshot.champions.filter(row => row.cost > 0).map(row => [row.apiName, row]));
      let ranked;
      const comps = () => ranked ??= CompFinder.ranked(state, {allowSparse: true});
      const emblems = new Set(snapshot.items.filter(row => row.type === "emblems").map(row => row.apiName));
      const isUnlistedEmblem = item => item.type === "emblems" && ![guide, ...comps().map(row => row.guide)]
        .some(comp => Academy.emblemHolders(comp, item.apiName, emblems).length);
      return {guide, snapshot, items, units, isUnlistedEmblem, targets: () => comps().filter(row => !row.blocked)};
    }

    function adviseHolder(context, item, lookup = unit => strictBuilds(unit, context.snapshot)) {
      const emblem = context.isUnlistedEmblem(item);
      return ItemAdvisor.advise(item.apiName, context.guide, emblem ? context.targets() : [], emblem,
        lookup, {units: context.units, items: context.items}, lastSnapshot?.inputs.hud.stage);
    }

    view.setAssignmentAdvice((state, itemId) => {
      const guide = Academy.currentGuide(state);
      const item = Academy.itemInfo(itemId);
      const checked = new Map();
      const recommended = new Map();
      const lookup = unit => Academy.isCurrent() && unit ? strictBuilds(unit, Academy.snapshot) : {status: "unavailable"};
      let suggested;
      if (guide && item) {
        const context = itemAdviceContext(state, guide);
        const result = adviseHolder(context, item, unit => {
          const data = lookup(unit);
          checked.set(unit, data);
          return data;
        });
        const unit = result.status === "match" ? result.build.unit : result.status === "carry" ? result.unit : null;
        suggested = context.units.get(unit)?.name;
        for (const row of result.alternatives ?? []) {
          if (ItemAdvisor.recommended(row.build.tier) && !recommended.has(row.build.unit)) recommended.set(row.build.unit, row.build.tier);
        }
      }
      return {suggested, recommended, reference: (unit, fetch = false) => fetch ? lookup(unit) : checked.get(unit)};
    });

    function prepareItemAdvice(state) {
      const guide = Academy.currentGuide(state);
      const inventory = new Set((boardInventory?.itemTotals ?? []).map(row => row.id));
      adviceRows = undefined;
      if (!guide) return;
      const targetsInQueue = new Set([...Academy.build(guide).entries.map(row => row.item),
        ...state.queue.filter(row => !row.done).map(row => row.item)]);
      for (const row of state.queue) {
        if (row.done && !componentOrder.includes(row.item)) {
          const api = Academy.itemInfo(row.item)?.apiName;
          if (api) inventory.add(api);
        }
      }
      for (const [id, count] of Object.entries(state.owned ?? {})) if (count > 0) inventory.add(componentId(id));
      const plannedItems = new Set(targetsInQueue);
      for (const id of targetsInQueue) {
        for (const part of byId[id]?.recipe ?? []) plannedItems.add(part);
      }
      const context = itemAdviceContext(state, guide);
      const possible = [...inventory].map(api => context.items.get(api)).filter(item => item && item.apiName !== ItemAdvisor.PLACEHOLDER
        && !["charms", "consumables"].includes(item.type));
      if (!possible.length) return;
      const owned = possible.flatMap(item => {
        const emblem = context.isUnlistedEmblem(item);
        const id = item.type === "components" ? short(item.apiName) : Academy.itemMap.get(item.apiName);
        return emblem || !plannedItems.has(id) ? [{item, emblem}] : [];
      });
      if (owned.length) adviceRows = {...context, owned};
    }

    function renderItemAdvice() {
      itemAdvice.hidden = !adviceRows;
      if (!adviceRows) {
        put("goal-item-cards", "");
        return;
      }
      const {guide, owned, units} = adviceRows;
      show("goal-item-title", `Item advice for ${guide.title}`);
      put("goal-item-cards", owned.map(({item, emblem}) => {
        const result = adviseHolder(adviceRows, item);
        const itemId = item.type === "components" ? short(item.apiName) : Academy.itemMap.get(item.apiName);
        const heading = `<h3 aria-label="${esc(item.name)}">${icon(itemId)}</h3>`;
        const shell = `<article class="goal-item-card" data-advice-item="${esc(item.apiName)}">${heading}`;
        if (result.status === "unused") return shell + "<p>No matching build.</p></article>";
        if (result.status === "loading") return shell + "<p>Checking builds…</p></article>";
        if (result.status === "unavailable") return shell + "<p>Builds unavailable.</p></article>";
        if (result.status === "carry") {
          return shell + `<p>Try ${esc(units.get(result.unit).name)}, the Academy guide’s main carry for ${esc(guide.title)}.</p></article>`;
        }
        if (result.status === "no-holder") {
          return shell + `<p>No good holder found for ${esc(guide.title)}.</p></article>`;
        }
        const linked = new Set([guide.id]);
        const renderBuild = ({comp, build}) => {
          const pivot = emblem && !CompFinder.goalLock && !linked.has(comp.id);
          linked.add(comp.id);
          return `<div class="holder-build"><strong>${esc(units.get(build.unit).name)} · ${esc(comp.title)}</strong>
          <div>${build.items.map(id => icon(Academy.itemMap.get(id))).join("")}</div>
          <small>MetaTFT across comps · ${ItemAdvisor.badge(build.tier)} · ${build.avg.toFixed(2)} average place · ${build.games.toLocaleString()} games</small>
          ${pivot ? `<span class="academy-tier tier-${esc(comp.tier)}">${esc(comp.tier)}</span> <button type="button" data-item-pivot="${esc(comp.id)}">Pivot to ${esc(comp.title)}</button>` : ""}</div>`;
        };
        return shell + [result, ...result.alternatives].map(renderBuild).join("") + "</article>";
      }).join(""));
    }

    itemAdvice.addEventListener("click", event => {
      const proposed = event.target.closest("[data-item-pivot]");
      if (!proposed) return;
      try {
        CompPicker.choose(proposed.dataset.itemPivot);
      } catch {
        show("toast", "This goal is no longer available.");
      }
    });

    const originalRender = view.getRender();
    function draw() {
      mergeBank();
      originalRender();
      const state = view.getState();
      const goal = Academy.currentGuide(state);
      const sides = {"shopping-title": "Carousel priorities", "queue-title": "Build Queue",
        "game-decisions-title": "Game decisions", "capture-shop-title": "Shop", "capture-craft-title": "Craftable items"};
      for (const [id, label] of Object.entries(sides)) show(id, goal ? `${label} for ${goal.title}` : label);
      drawOwnership();
      drawDetectedComp();
      drawSmeech();
      drawAcademyBuild(goal, Boolean(state.activeComp));
      drawBoardItems(state);
      prepareItemAdvice(state);
      renderItemAdvice();
      if (lastSnapshot?.augment.popup?.open) {
        renderAugments(lastSnapshot, usableCatalog(lastSnapshot), state);
      }
      lastDecisionKey = undefined;
      void syncPlan();
    }
    view.setRender(draw);

    const edit = view.getMutate();
    view.setMutate((action, message) => {
      edit(() => {
        const before = view.getState();
        const previousPin = before.activeComp;
        const counts = { ...before.owned };
        const previousCompleted = completedCounts(before);
        action();
        const after = view.getState();
        if (after.activeComp?.id && (after.activeComp.id !== previousPin?.id ||
            after === before && after.activeComp !== previousPin)) {
          after.goalSource = "manual";
          selectPin("manual");
          remindForSeraphine(after);
        }
        if (!after.enteredComponents && after !== before && !after.queue.length && !Object.keys(after.owned).length) {
          captured = {};
          bag = {};
          autoAugments = {};
          after.enteredComponents = {};
          after.enteredCompleted = [];
          return;
        }
        after.enteredComponents ??= cleanOverrides(before.enteredComponents);
        for (const id of componentOrder) {
          if ((counts[id] ?? 0) !== (after.owned[id] ?? 0)) after.enteredComponents[id] = after.owned[id] ?? 0;
        }
        const currentCompleted = completedCounts(after);
        const differences = [...new Set([...Object.keys(previousCompleted), ...Object.keys(currentCompleted)])]
          .filter(id => previousCompleted[id] !== currentCompleted[id]);
        after.enteredCompleted = cleanCompleted([...(after.enteredCompleted ?? before.enteredCompleted ?? []), ...differences]);
      }, message);
    });
    function clearLocalGame() {
      captured = {};
      bag = {};
      autoAugments = {};
      itemScanId = null;
      scanButton.disabled = false;
      show("item-scan-note", "");
      CompFinder.goalLock = null;
      heldShop = [];
      heldCrafts = [];
      resetRing();
      lastDecisionKey = craftKey = boardKey = lastSnapshot = boardInventory = undefined;
      boardPriority = [];
      boardPriorityGoal = boardPriorityQueue = undefined;
      selectPin(null);
      view.setState({ queue: [], owned: {}, pins: [], enteredComponents: {} });
      view.getHistory().length = 0;
      view.save();
      dismissedAugmentRound = activeAugmentRound = null;
      clearSmeech();
      document.querySelectorAll("dialog[open]").forEach(dialog => dialog.close());
      Object.keys(badgeFields).forEach(field => show("hud-" + field, "?"));
      for (const id of ["shop-slots", "capture-craftable", "carousel-pick", "carousel-alternatives", "taken-augments"]) put(id, "");
      takenAugments.hidden = true;
      ring.hidden = true;
      show("tempo", "");
      draw();
    }

    document.addEventListener("carousel-new-game", async () => {
      if (resetting) return;
      resetting = true;
      const button = document.querySelector('[data-action="reset"]');
      button.disabled = true;
      try {
        const response = await fetch("/new-game", {method: "POST", signal: AbortSignal.timeout(3500)});
        if (!response.ok) throw new Error("Reset failed");
        match = (await response.json()).match;
        clearLocalGame();
      } catch {
        show("toast", "Couldn’t start a new game. Try again.");
      } finally {
        resetting = false;
        button.disabled = false;
      }
    });
    el("app").addEventListener("click", event => {
      if (event.target.closest('[data-action="undo"]')) {
        const previous = view.getState().activeComp?.id;
        queueMicrotask(() => {
          const state = view.getState();
          if (state.activeComp?.id !== previous) {
            state.goalSource = "manual";
            selectPin("manual");
            remindForSeraphine(state);
          }
          draw();
          view.save();
        });
      }
    });

    function applyReadings(data) {
      let changed = false;
      const state = view.getState();
      if (data.itemBench.fresh) {
        captured = Object.fromEntries(data.itemBench.components.map(row => [short(row.id), row.count]));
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
      const nextAugments = Object.fromEntries(data.inputs.held
        .map(({round, id}) => [AugmentAdvisor.stages.indexOf(round), id]).filter(([index]) => index >= 0));
      if (JSON.stringify(nextAugments) !== JSON.stringify(autoAugments)) {
        autoAugments = nextAugments;
        changed = true;
      }
      return changed;
    }

    function renderTakenAugments(rows, marks) {
      takenAugments.hidden = !rows?.length;
      put(takenAugments.id, rows?.length ? "<strong>Taken augments</strong>" + rows.map(row => {
        const icon = `<img src="/augment-icons/${encodeURIComponent(row.id)}" alt="${esc(row.name)}" title="${esc(row.name)} · ${esc(row.round)}">`;
        return marks?.[row.round] === row.id
          ? `<button type="button" data-mark-augment="${esc(row.id)}" data-round="${esc(row.round)}" aria-label="Undo ${esc(row.name)}">${icon}Undo</button>`
          : icon;
      }).join("") : "");
    }

    let markingAugment = false;
    async function markAugment(event) {
      const button = event.target.closest("[data-mark-augment]");
      if (!button || markingAugment || resetting || match === undefined) return;
      markingAugment = true;
      const matchAtClick = match;
      try {
        const response = await fetch("/mark-augment", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({match, stage: button.dataset.round, id: button.dataset.markAugment}),
          signal: AbortSignal.timeout(1800),
        });
        if (matchAtClick === match && augmentDialog.open) {
          show("augment-mark-note", response.ok ? "" : "That offer is no longer open.");
        }
      } catch {
        if (matchAtClick === match && augmentDialog.open) show("augment-mark-note", "Couldn’t mark the augment.");
      } finally {
        markingAugment = false;
      }
    }

    function renderAugments(data, current, state) {
      const popup = data.augment.popup;
      if (!popup?.open) {
        show("augment-mark-note", "");
        augmentDialog.close();
        dismissedAugmentRound = null;
        return;
      }
      const round = popup.stage ?? "unread";
      if (dismissedAugmentRound === round) return;
      activeAugmentRound = round;
      const guide = Academy.currentGuide(state);
      const top = !state.activeComp && popup.basis?.kind === "top-ranked" ? popup.basis : null;
      const name = guide?.title ?? top?.name;
      const advice = current && (guide ? popup.selectedComp === guide.id : popup.selectedComp === null);
      const verdict = popup.verdict.action === "taken" || advice ? popup.verdict : {action: "unavailable"};
      augmentDialog.dataset.verdict = verdict.action;
      const lines = {pass: name ? `None of these fit ${name}` : "No good pick here",
        hold: "Can’t read enough offers yet",
        unavailable: guide && current ? `Waiting for advice for ${guide.title}` : "Augment advice unavailable"};
      show("captured-augment-verdict", verdict.action === "take" ? "TAKE " + verdict.name :
        verdict.action === "reroll" ? `REROLL ${verdict.name} first` :
        verdict.action === "taken" ? `Taken · ${verdict.name}` : lines[verdict.action]);
      const basis = el("augment-recommendation-basis");
      basis.hidden = !name;
      show(basis.id, guide ? `Goal: ${name}` : top ? `Top-ranked comp: ${name}` : "");
      put("capture-augments", Array.from({ length: 3 }, (_, slot) => {
        const row = popup.offers[slot];
        const veto = advice && (row?.boardTransform || row?.damageMismatch);
        const named = row?.name && row.name === verdict.name;
        const action = named && verdict.action === "reroll" ? "reroll" :
          !veto && named && verdict.action === "take" ? "take" : veto ? "never" :
          advice && verdict.action === "reroll" && row?.action === "take" ? "keep" : "";
        const label = {take: "Take", reroll: "Reroll", never: "Never take", keep: "Keep"}[action] ?? "";
        const fits = advice ? row?.comps?.map(comp => comp.name).join(", ") : "";
        const marked = Boolean(row?.id && row.id === popup.marked);
        const canMark = row?.id && AugmentAdvisor.stages.includes(round);
        return `<article class="capture-card" data-call="${action}" data-taken="${marked}">
          <h4>${row?.name ? esc(row.name) : "—"}
            <span class="academy-tier offer-tier tier-${esc(row?.tier ?? "C")}" title="${row?.academyTier ? "TFTAcademy tier" : row?.tier ? "Companion fit tier" : "Tier unavailable"}">${esc(row?.tier ?? "?")}</span></h4>
          ${label ? `<p class="capture-call">${label}</p>` : ""}
          ${veto ? `<p>${esc(row.reason)}</p>` : ""}
          ${fits ? `<p>${esc(fits)}</p>` : ""}
          ${canMark ? `<button class="mark-augment" type="button" aria-pressed="${marked}" aria-label="${marked ? "Undo" : "Mark taken"} ${esc(row.name)}" data-mark-augment="${esc(row.id)}" data-round="${esc(round)}">${marked ? "✓ Taken · Undo" : "Mark taken"}</button>` : ""}
          </article>`;
      }).join(""));
      if (!augmentDialog.open && !seraphineReminder.open) augmentDialog.showModal();
    }

    const augmentDialog = el("augment-popup");
    let activeAugmentRound, dismissedAugmentRound;
    augmentDialog.addEventListener("click", markAugment);
    takenAugments.addEventListener("click", markAugment);
    el("close-captured-augments").addEventListener("click", () => {
      dismissedAugmentRound = activeAugmentRound;
      augmentDialog.close();
    });
    augmentDialog.addEventListener("cancel", () => { dismissedAugmentRound = activeAugmentRound; });

    const smeechDialog = el("smeech-dialog");
    const smeechSearch = el("smeech-search");
    const smeechBrowse = el("smeech-browse-comps");
    let smeechPicks = [];
    let smeechRequest, smeechMetaKey, smeechMeta, smeechRankingKey;
    let smeechRows = [];
    let smeechRanked = [];

    function cancelSmeechLookup() {
      smeechRequest?.abort();
      smeechRequest = smeechMetaKey = smeechMeta = smeechRankingKey = undefined;
    }

    function clearSmeech() {
      cancelSmeechLookup();
      smeechPicks = [];
      smeechRows = [];
      smeechRanked = [];
      smeechSearch.value = "";
    }

    function readSmeechHolders(picks) {
      const key = JSON.stringify([revision, smeechPicks]);
      if (key === smeechMetaKey) return;
      cancelSmeechLookup();
      smeechMetaKey = key;
      const request = new AbortController();
      smeechRequest = request;
      const signal = AbortSignal.any([request.signal, AbortSignal.timeout(5000)]);
      const ids = [...new Set(picks.map(item => item.apiName))];
      const patch = Academy.snapshot.patch;
      void Promise.allSettled(ids.map(id => view.fetchEmblemHolders(id, patch, signal))).then(results => {
        if (request.signal.aborted) return;
        smeechMeta = {
          holders: new Map(ids.flatMap((id, i) => results[i].status === "fulfilled" ? [[id, results[i].value]] : [])),
          missing: results.some(result => result.status === "rejected"),
        };
        drawSmeech();
      });
    }

    function drawSmeech() {
      if (!smeechDialog.open) return;
      const live = Academy.live && lastSnapshot?.augment.dataStatus === "live";
      const catalog = live ? EmblemExplorer.catalog().filter(item => item.apiName !== ItemAdvisor.PLACEHOLDER) : [];
      const byApi = new Map(catalog.map(item => [item.apiName, item]));
      if (live) smeechPicks = smeechPicks.filter(id => byApi.has(id));
      const picks = live ? smeechPicks.map(id => byApi.get(id)) : [];
      const full = picks.length === 3;
      smeechBrowse.hidden = !full;
      const query = smeechSearch.value.trim().toLowerCase();
      const emblemIcon = id => icon(Academy.itemMap.get(id));
      put("smeech-picks", picks.map((item, index) => `<button type="button" data-remove-smeech="${index}" aria-label="Remove ${esc(item.name)}">${emblemIcon(item.apiName)}${esc(item.name)} ×</button>`).join(""));
      smeechSearch.hidden = !live || full;
      put("smeech-emblems", full ? "" : catalog.filter(item => item.name.toLowerCase().includes(query)).map(item =>
        `<button type="button" data-pick-smeech="${esc(item.apiName)}" aria-label="${esc(item.name)}">${emblemIcon(item.apiName)}${esc(item.name)}</button>`).join(""));
      if (!full) {
        cancelSmeechLookup();
        smeechRows = [];
        smeechRanked = [];
        put("smeech-results", "");
        show("smeech-status", live ? `Choose ${3 - picks.length} ${picks.length === 2 ? "emblem" : "emblems"}` :
          Academy.status === "saved" ? "Live data unavailable. The app is showing saved data." : "Live data unavailable.");
        return;
      }
      readSmeechHolders(picks);
      const state = view.getState();
      const owned = state.queue.filter(row => row.done).map(row => Academy.itemInfo(row.item)?.apiName);
      const held = CompFinder.heldAugments(state);
      const key = JSON.stringify([smeechMetaKey, owned, held, Boolean(smeechMeta)]);
      if (key !== smeechRankingKey) {
        smeechRankingKey = key;
        const ranked = smeechRanked = SmeechFinder.rank(Academy, picks, {meta: smeechMeta?.holders, completed: owned, held});
        smeechRows = SmeechFinder.groups(ranked);
        put("smeech-results", smeechRows.map(({label, row}, index) => {
          const tier = row.guide.tier === "X" ? "X · Unlocked" : row.tier;
          const holders = row.used.map(pick => `<span>${emblemIcon(pick.itemId)}${esc(pick.emblem.name)} · ${esc(pick.holder)} · ${esc(pick.trait.name)} ${pick.breakpoint}</span>`).join("");
          const reason = SmeechFinder.dropReason(row, ranked);
          return `<article class="smeech-result"><small>${label}</small><header><h3>${esc(row.guide.title)}</h3>
            <span class="academy-tier tier-${row.tier}">${tier}</span><span>${row.used.length}/3 emblems</span></header>
            <div class="smeech-holders">${holders}</div>${reason ? `<p>${esc(reason)}</p>` : ""}
            <button type="button" data-aim-smeech="${index}" aria-label="Aim for ${esc(row.guide.title)}">Aim here</button></article>`;
        }).join(""));
      }
      show("smeech-status", smeechRows.length ? smeechMeta?.missing ? "MetaTFT holder data is incomplete. Showing verified fits." : "" :
        !smeechMeta ? "Checking MetaTFT holders…" :
        smeechMeta.missing ? "No verified fit. Some MetaTFT holder data is unavailable." : "No guide reaches a breakpoint with a verified holder.");
    }

    function aimSmeech(row, manual = false) {
      if (!Academy.live || lastSnapshot?.augment.dataStatus !== "live") throw new Error("Live data unavailable.");
      const state = view.getState();
      const next = {...state, queue: state.queue.map(item => ({...item}))};
      const counted = new Set();
      const offered = EmblemExplorer.catalog();
      for (const [index, id] of smeechPicks.entries()) {
        const emblem = offered.find(item => item.apiName === id);
        const destination = row.used.find(pick => pick.index === index);
        const item = Academy.itemMap.get(destination?.itemId ?? id);
        const recorded = next.queue.find(row => row.done && !counted.has(row.uid)
          && emblem.apiNames.has(Academy.itemInfo(row.item)?.apiName));
        if (recorded) {
          recorded.item = item;
          counted.add(recorded.uid);
        } else {
          const uid = crypto.randomUUID();
          next.queue.push({uid, item, done: true, received: true, used: {}, usedSources: {}, champion: ""});
          counted.add(uid);
        }
      }
      CompFinder.choose(next, row.guide.id, {manual});
      view.getMutate()(() => view.setState(next), `${row.guide.title} selected.`);
      smeechDialog.close();
    }

    smeechButton.addEventListener("click", () => {
      smeechDialog.showModal();
      drawSmeech();
    });
    el("close-smeech").addEventListener("click", () => smeechDialog.close());
    smeechBrowse.addEventListener("click", () => CompPicker.open("", id => {
      const guide = Academy.snapshot.guides.find(guide => guide.id === id);
      if (!guide || smeechPicks.length !== 3) throw new Error("Choose three emblems before aiming.");
      aimSmeech(smeechRanked.find(row => row.guide.id === id) ?? {guide, used: []}, true);
    }));
    smeechDialog.addEventListener("close", cancelSmeechLookup);
    smeechSearch.addEventListener("input", drawSmeech);
    smeechDialog.addEventListener("click", event => {
      const button = event.target.closest("button");
      if (!button) return;
      if (button.dataset.aimSmeech !== undefined) {
        const match = smeechRows[Number(button.dataset.aimSmeech)];
        if (match) {
          try { aimSmeech(match.row); }
          catch (error) { show("smeech-status", error.message); }
        }
        return;
      }
      if (button.dataset.removeSmeech !== undefined) {
        smeechPicks.splice(Number(button.dataset.removeSmeech), 1);
      } else if (button.dataset.pickSmeech && smeechPicks.length < 3) {
        smeechPicks.push(button.dataset.pickSmeech);
        smeechSearch.value = "";
      } else return;
      drawSmeech();
    });

    function renderShop(data, current, state) {
      const guide = Academy.currentGuide(state);
      const members = new Set(guide?.finalComp.map(unit => unit.apiName) ?? []);
      const gold = data.inputs.hud.gold ?? data.fields.gold.lastKnown?.value;
      put("shop-slots", Array.from({ length: 5 }, (_, index) => {
        const slot = data.shop.slots[index];
        if (slot?.fresh) heldShop[index] = {...slot, championId: data.inputs.shop[index]?.id};
        const known = heldShop[index];
        let action = guide && known?.guide === guide.id ? known.action ?? "" : "";
        if (current && guide && known) {
          if (!members.has(known.championId)) action = "ignore";
          else if (gold != null) action = gold >= known.cost ? "buy" : "unaffordable";
          else action = "";
          known.guide = guide.id;
          known.action = action;
        }
        return `<article class="capture-card" data-call="${action}" data-stale="${!slot?.fresh}"><h4>${known ? esc(known.name) : "—"}</h4>
          <p>${known ? esc(known.cost) + " gold" : ""}</p><strong class="capture-call">${esc(calls[action] ?? "")}
            ${action ? ` · ${esc(guide.tier)}` : ""}</strong></article>`;
      }).join(""));
    }

    function usableCatalog(data) {
      return Academy.isCurrent() && Academy.status === data.augment.dataStatus && data.inputs.catalogRevision === revision;
    }

    function renderDecisions(data) {
      const state = view.getState();
      const current = usableCatalog(data);
      const payload = [current, state.activeComp?.id, data.game, data.fields.stage.fresh, data.inputs.hud, data.augment.popup, data.augment.taken, data.augment.marks,
        data.shop.slots, data.inputs.shop, data.compRecommendation.tempo, data.itemBench.fresh];
      const key = JSON.stringify(payload);
      if (key === lastDecisionKey) return;
      lastDecisionKey = key;

      renderAugments(data, current, state);
      renderTakenAugments(data.augment.taken, data.augment.marks);
      renderShop(data, current, state);
      const actual = data.capture === "capturing" || data.capture === "fixture";
      for (const field of Object.keys(badgeFields)) {
        const value = data.game?.[field] ?? data.fields[field]?.lastKnown?.value;
        show("hud-" + field, actual ? value ?? "?" : "?");
      }
      const goalMatches = data.goal?.id && data.goal.id === state.activeComp?.id;
      const tempo = current && goalMatches && data.compRecommendation.tempo.action !== "unavailable";
      if (tempo) show("tempo", data.compRecommendation.tempo.text);
      else if (!goalMatches) show("tempo", "");
      el("tempo").dataset.stale = !tempo;

      const entered = state.enteredComponents ?? {};
      const read = data.itemBench.fresh
        ? Object.fromEntries(data.itemBench.components.map(row => [short(row.id), row.count])) : {};
      // Held counts keep the Component rail stable without promoting an unread
      // slot into a new live craft or carousel call.
      const owned = { ...read, ...entered };
      const ready = current && goalMatches && data.inventory.fresh;
      if (!goalMatches) heldCrafts = [];
      if (ready) {
        const next = JSON.stringify([state.queue, owned, data.boardItems?.fresh, data.inventory?.suggestions]);
        if (next !== craftKey) {
          craftKey = next;
          heldCrafts = data.boardItems?.fresh || data.itemBench.completed?.length ? data.inventory.suggestions.map(item => ({
            id: Academy.itemMap.get(item.id), onBoard: item.onBoard,
          })).filter(item => item.id) : [...new Set(state.queue.filter(q => !q.done && Tracker.canCraft(owned, byId[q.item]))
            .map(q => q.item))].map(id => ({ id }));
        }
      }
      el("capture-craftable").dataset.stale = !ready;
      put("capture-craftable", heldCrafts.map(item => `<span>${icon(item.id)}${item.onBoard ? " Finish on board" : ""}</span>`).join(""));
    }

    function ringArt(row) {
      const item = row.itemId.startsWith("DA_Component_") ? short(row.itemId) : Academy.itemMap.get(row.itemId);
      return icon(item);
    }

    function syncRingMarkers(rows, pick) {
      const present = new Set(rows.map(row => row.id));
      for (const [id, marker] of markers) {
        if (!present.has(id)) {
          marker.remove();
          markers.delete(id);
        }
      }
      for (const row of rows) {
        let marker = markers.get(row.id);
        if (!marker) {
          marker = document.createElement("span");
          marker.className = "ring-marker";
          marker.dataset.ringId = row.id;
          marker.innerHTML = `${ringArt(row)}<span>${esc(row.item)}</span>`;
          ringMap.append(marker);
          markers.set(row.id, marker);
        }
        const selected = pick?.id === row.id;
        marker.classList.toggle("pick", selected);
        const label = row.item + (selected ? " · take" : "");
        if (marker.getAttribute("aria-label") !== label) marker.setAttribute("aria-label", label);
      }
    }

    function resetRing() {
      heldRing = positionStage = undefined;
      motion.reset();
      syncRingMarkers([]);
    }

    function renderCarousel(data, fresh) {
      const carousel = data.carousel;
      const active = fresh && usableCatalog(data) && carousel.fresh;
      if (active) {
        if (positionStage !== carousel.stage) resetRing();
        positionStage = carousel.stage;
        heldRing = {rows: motion.read(carousel.candidates, carousel.sample, performance.now(), carousel.sampleAgeMs)};
      } else if (fresh && data.fields.stage.fresh && data.game?.stage !== positionStage) {
        resetRing();
      }
      if (fresh && heldRing) {
        const plan = displayPlan(view.getState());
        const current = Academy.currentGuide(plan);
        const priority = current && current.id === carousel.comp?.id && queueKey(plan) === JSON.stringify(carousel.queue)
          ? carousel.priority
          : DecisionPlanner.carousel(plan).map(row => ({id: componentId(row.id), name: byId[row.id].name, oddsReason: row.oddsReason}));
        const order = new Map(priority.map((row, index) => [row.id, {...row, index}]));
        const ranked = heldRing.rows.filter(row => order.has(row.itemId))
          .sort((a, b) => order.get(a.itemId).index - order.get(b.itemId).index);
        const pick = ranked[0];
        Object.assign(heldRing, {pick, alternatives: ranked.slice(1), reason: pick && order.get(pick.itemId).oddsReason,
          missing: pick && priority[0]?.id !== pick.itemId ? priority[0]?.name : null});
      }
      const pick = heldRing?.pick;
      ring.hidden = !positionStage;
      ring.dataset.stale = !active;
      put("carousel-pick", pick ? `${ringArt(pick)}<div>${!heldRing.reason && heldRing.missing ? `<span>${esc(heldRing.missing)} is gone</span>` : ""}
        <strong>Take ${esc(pick.item)}</strong>${heldRing.reason ? `<span>${esc(heldRing.reason)}</span>` : ""}</div>` : "");
      const alternatives = heldRing?.alternatives ?? [];
      put("carousel-alternatives", alternatives.length ? `<span>Next best</span>${alternatives.map(row =>
        `<span class="ring-option">${ringArt(row)}${esc(row.item)}</span>`).join("")}` : "");
      const rows = heldRing?.rows ?? [];
      syncRingMarkers(rows, pick);
      paintRing(performance.now(), rows);
      if (heldRing?.rows.length && !animatingRing) {
        animatingRing = true;
        animateRing(performance.now());
      }
    }

    function animateRing(now) {
      const rows = heldRing?.rows;
      if (!rows?.length || ring.hidden) {
        animatingRing = false;
        return;
      }
      paintRing(now, rows);
      requestAnimationFrame(animateRing);
    }

    function paintRing(now, rows) {
      const width = ringMap.clientWidth, height = ringMap.clientHeight;
      for (const row of rows) {
        const marker = markers.get(row.id);
        const {x, y} = motion.position(row, now);
        const left = (x - .21) / .58 * width;
        const top = (y - .15) / .70 * height;
        marker.style.transform = `translate3d(${left}px, ${top}px, 0) translate(-50%, -50%)`;
      }
    }

    async function poll() {
      try {
        if (resetting) return;
        const version = pinVersion;
        const response = await fetch("/state", { signal: AbortSignal.timeout(2000) });
        if (!response.ok) throw new Error("Feed unavailable");
        const next = await response.json();
        if (resetting || match !== undefined && next.match < match) return;
        const stageChanged = lastSnapshot?.inputs.hud.stage !== next.inputs.hud.stage;
        const detectionChanged = lastSnapshot?.academyOverlay?.id !== next.academyOverlay?.id;
        const marksChanged = JSON.stringify(lastSnapshot?.augment.marks) !== JSON.stringify(next.augment.marks);
        lastSnapshot = next;
        let redraw = false;
        if (match !== undefined && match !== next.match) {
          match = next.match;
          clearLocalGame();
          redraw = true;
        }
        const status = next.augment.dataStatus;
        if (next.inputs.catalogRevision && (Academy.status !== status || next.inputs.catalogRevision !== revision)) {
          redraw = (await refreshCatalog(Academy)).changed || redraw;
        } else if (!next.inputs.catalogRevision && status !== Academy.status) {
          redraw = useCatalog(Academy, {data: null, status, fetchedAt: null}) || redraw;
        }
        if (match !== next.match) savedPlan = "";
        match = next.match;
        if (itemScanId !== null && next.itemScan?.id >= itemScanId && next.itemScan.status !== "pending") {
          show("item-scan-note", next.itemScan.message ?? "");
          scanButton.disabled = false;
          itemScanId = null;
          redraw = true;
        }
        if (next.inputs.catalogRevision) {
          const observed = {}, completed = {};
          for (const row of next.inventory.itemTotals ?? []) {
            if (row.id.startsWith("DA_Component_") && row.equipped) observed[row.id] = row.equipped;
            else if (!row.id.startsWith("DA_Component_")) completed[row.id] = row.count;
          }
          boardInventory = {...next.inventory, equippedComponents: observed, observedCompleted: completed};
          boardPriority = next.carousel.priority;
          boardPriorityGoal = next.goal?.id;
          boardPriorityQueue = JSON.stringify(next.carousel.queue);
        } else {
          boardInventory = next.inventory;
        }
        const lock = next.compRecommendation.lock ?? null;
        if (JSON.stringify(CompFinder.goalLock ?? null) !== JSON.stringify(lock)) {
          CompFinder.goalLock = lock;
          redraw = true;
        }
        const nextBoardKey = JSON.stringify([boardInventory?.itemTotals, boardInventory?.ownedStrip, boardInventory?.equippedComponents,
          boardInventory?.observedCompleted, boardPriority, boardPriorityGoal, boardPriorityQueue, next.inventory.suggestions]);
        if (boardKey !== nextBoardKey) {
          redraw = true;
          craftKey = undefined;
          boardKey = nextBoardKey;
          DecisionPlanner.carouselRevision = (DecisionPlanner.carouselRevision ?? 0) + 1;
        }
        redraw = applyReadings(next) || marksChanged || redraw;
        if (next.pin && usableCatalog(next) && (lock || !pendingSelection && version === pinVersion)) {
          if (lock && pendingSelection) selectPin(null);
          redraw = applyPin(next.pin) || redraw;
        }
        if (redraw) draw();
        else {
          if (detectionChanged) drawDetectedComp();
          if (stageChanged) {
            renderItemAdvice();
            document.dispatchEvent(new Event("carousel-item-advice-updated"));
          }
        }
        void syncPlan();
        renderDecisions(next);
        drawSmeech();
        renderCarousel(next, true);
      } catch {
        // Keep card layout during a missed poll, but suppress expired calls.
        if (lastSnapshot) renderCarousel(lastSnapshot, false);
        lastDecisionKey = undefined;
      } finally {
        setTimeout(poll, positionStage ? 300 : 400);
      }
    }
    draw();
    poll();
  }

  return { attach, catalog, cleanCompleted, cleanOverrides, fetchMeta, refreshCatalog, useCatalog };
})();
