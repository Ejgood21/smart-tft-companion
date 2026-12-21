"use strict";

const SmeechFinder = (() => {
  const advisor = typeof module === "undefined" ? ItemAdvisor : require("./item_advisor.js");
  const tierPoints = {S: 36, A: 28, B: 6, C: -18, D: -26};
  const usePenalty = {final: 0, alternate: 2, flex: 5, academy: 5, meta: 7};
  const emblemPoints = 14;
  const swapPenalty = 5;
  const closeWithin = 8;

  function rank(academy, picks, {meta = new Map(), completed = [], held = []} = {}) {
    if (!academy.live || picks.length !== 3) return [];
    const {guides, champions, traits, items} = academy.snapshot;
    const units = new Map(champions.filter(row => row.cost >= 1 && row.cost <= 5).map(row => [row.apiName, row]));
    const traitKeys = new Map(traits.flatMap(trait => [[trait.apiName, trait], [trait.id, trait]]));
    const emblemIds = new Set(items.filter(item => item.type === "emblems").map(item => item.apiName));
    const owned = new Set(completed);
    const offers = picks.map(emblem => ({emblem, trait: traitKeys.get(emblem.trait)}));
    const ranked = [];

    for (const guide of guides) {
      const gate = academy.gate(guide);
      const needsEmblem = gate?.type === "emblem" && !owned.has(gate.id);
      if (needsEmblem && !picks.some(item => item.apiNames.has(gate.id))) continue;
      if (gate?.type === "item" && !owned.has(gate.id) || gate?.type === "augment" && !held.includes(gate.id)) continue;
      if (guide.tier === "X" && !gate) continue;
      const tier = guide.tier === "X" ? "A" : guide.tier;
      if (!Object.hasOwn(tierPoints, tier)) continue;

      const board = [...new Map(guide.finalComp.map(row => [row.apiName, row])).values()];
      const itemed = advisor.itemedUnits(board, units);
      const base = new Map();
      const native = new Map();
      for (const {apiName} of board) {
        const unit = units.get(apiName);
        if (!unit) continue;
        const contributions = unit.traitContributions ? Object.entries(unit.traitContributions)
          : [...new Set([...unit.traitKeys, ...unit.traits].map(key => traitKeys.get(key)?.apiName))].map(key => [key, 1]);
        const own = new Set();
        for (const [key, count] of contributions) {
          const trait = traitKeys.get(key);
          if (!trait || !Number.isInteger(count) || count <= 0 || own.has(trait.apiName)) continue;
          own.add(trait.apiName);
          base.set(trait.apiName, (base.get(trait.apiName) ?? 0) + count);
        }
        native.set(apiName, own);
      }

      const options = offers.map(({emblem, trait}, index) => {
        if (!trait?.breakpoints.length) return [];
        const routes = [...emblem.apiNames].flatMap(id =>
          academy.emblemHolders(guide, id, emblemIds).map(row => ({...row, itemId: id})));
        return itemed.flatMap(row => {
          if (native.get(row.apiName).has(trait.apiName)) return [];
          const planned = routes.filter(holder => holder.apiName === row.apiName)
            .sort((a, b) => usePenalty[a.use] - usePenalty[b.use])[0];
          const sourced = emblem.recommendedChampions.includes(row.apiName) ? "academy"
            : meta.get(emblem.apiName)?.some(holder => holder.id === row.apiName) ? "meta" : null;
          const use = planned?.use ?? sourced;
          if (!use) return [];
          const slots = row.items.filter(id => !emblemIds.has(id))
            .reduce((count, id) => count + academy.slotCost(academy.itemMap.get(id)), 0);
          const itemId = needsEmblem && emblem.apiNames.has(gate.id) ? gate.id : planned?.itemId ?? emblem.apiName;
          return [{index, emblem, trait, itemId, unit: row.apiName, holder: units.get(row.apiName).name, use, slots}];
        });
      });

      const best = new Map();
      function allocate(index, used) {
        if (index < offers.length) {
          allocate(index + 1, used);
          for (const row of options[index]) {
            const onHolder = used.filter(pick => pick.unit === row.unit);
            if (onHolder.length >= 3 || onHolder.some(pick => pick.trait === row.trait)) continue;
            allocate(index + 1, [...used, row]);
          }
          return;
        }
        if (!used.length || needsEmblem && !used.some(row => row.itemId === gate.id)) return;
        const additions = new Map(), equipped = new Map();
        for (const row of used) {
          additions.set(row.trait, (additions.get(row.trait) ?? 0) + 1);
          equipped.set(row.unit, (equipped.get(row.unit) ?? 0) + 1);
        }
        // Each copy must contribute to the attained breakpoint. Spare copies
        // past the last breakpoint cannot make an otherwise forced comp win.
        if (used.some(row => !row.trait.breakpoints.includes((base.get(row.trait.apiName) ?? 0) + additions.get(row.trait)))) return;
        const swaps = [...equipped].map(([unit, count]) => Math.max(0, count + used.find(row => row.unit === unit).slots - 3));
        if (swaps.some(count => count > 1)) return;
        const replacements = swaps.reduce((n, count) => n + count, 0);
        const forced = used.reduce((score, row) => score + usePenalty[row.use], 0) + replacements * swapPenalty;
        const score = tierPoints[tier] + used.length * emblemPoints - forced;
        const previous = best.get(used.length);
        if (!previous || score > previous.score) {
          best.set(used.length, {guide, tier, score, forced, replacements,
            used: used.map(row => ({...row, breakpoint: (base.get(row.trait.apiName) ?? 0) + additions.get(row.trait)})),
            dropped: picks.filter((_, i) => !used.some(row => row.index === i))});
        }
      }
      allocate(0, []);
      ranked.push(...best.values());
    }
    return ranked.sort((a, b) => b.score - a.score || b.used.length - a.used.length
      || a.forced - b.forced || a.guide.title.localeCompare(b.guide.title));
  }

  function groups(ranked) {
    const strong = ranked.filter(row => advisor.recommended(row.tier));
    const options = strong.length ? strong : ranked.filter(row => row.tier === "B");
    const [best] = options;
    if (!best) return [];
    const result = [{label: "Best overall", row: best}];
    const seen = new Set([best.guide.id]);
    const close = options.filter(row => best.score - row.score <= closeWithin);
    for (const count of [3, 2]) {
      const row = close.find(option => option.used.length === count && !seen.has(option.guide.id));
      if (!row) continue;
      result.push({label: best.used.length === count ? "Close alternative" : count === 3 ? "Best using all 3" : "Best using 2", row});
      seen.add(row.guide.id);
    }
    return result;
  }

  function dropReason(row, ranked) {
    if (!row.dropped.length) return "";
    const names = row.dropped.map(item => item.name).join(" and ");
    const fuller = ranked.find(option => option.used.length > row.used.length && advisor.recommended(option.tier)
      && row.used.every(pick => option.used.some(other => other.index === pick.index)));
    if (!fuller && row.used.length === 2) {
      return `Drop ${names} — no S/A fit uses all three with verified holders.`;
    }
    if (!fuller) return `Drop ${names} — no S/A fit reaches another breakpoint with these emblems.`;
    if (tierPoints[row.tier] > tierPoints[fuller.tier] && row.score >= fuller.score) {
      return `Drop ${names} — ${row.guide.title} is ${row.tier} tier and ${fuller.guide.title} is ${fuller.tier} tier.`;
    }
    if (row.replacements < fuller.replacements) return `Drop ${names} — the fuller fit replaces more guide items.`;
    if (row.forced < fuller.forced) return `Drop ${names} — the fuller fit needs less-supported holders.`;
    return `Drop ${names} — this guide only reaches breakpoints with the listed emblems.`;
  }

  return {rank, groups, dropReason};
})();

if (typeof module !== "undefined") module.exports = SmeechFinder;
