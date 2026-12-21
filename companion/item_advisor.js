"use strict";

const ItemAdvisor = (() => {
  const PLACEHOLDER = "TFT_Emblem_CHANGEME";
  const tiers = "SABCD";
  const compTiers = "SABX";
  const recommended = tier => tier === "S" || tier === "A";

  function badge(tier) {
    if (typeof tier !== "string" || tier.length !== 1 || !tiers.includes(tier)) return "";
    const strong = recommended(tier);
    return `<span class="meta-tier" data-tier="${tier}" data-recommended="${strong}"><b>${tier}</b>${strong ? "Recommended" : "Below threshold"}</span>`;
  }

  function validBuild(build, item, known) {
    return typeof build.tier === "string" && build.tier.length === 1 && tiers.includes(build.tier)
      && build.items.length === 3 && build.items.includes(item)
      && build.items.every(id => id !== PLACEHOLDER && known.has(id));
  }

  function matchingBuilds(item, snapshots, known) {
    const candidates = [...snapshots].flatMap(([unit, snapshot]) => snapshot.status === "ready"
      ? snapshot.builds.filter(build => validBuild(build, item, known)).map(build => ({...build, unit}))
      : []);
    return candidates.sort((a, b) => tiers.indexOf(a.tier) - tiers.indexOf(b.tier)
      || b.games - a.games || a.avg - b.avg || a.unit.localeCompare(b.unit));
  }

  const itemedUnits = (rows, known) => rows.filter(row => row.items?.length && known.has(row.apiName));

  function adviseGoal(item, goal, lookup, known, stage) {
    const early = /^[1-3]-\d+$/.test(stage ?? "") ? goal.earlyComp ?? [] : [];
    const holders = new Set(itemedUnits([...goal.finalComp, ...early], known.units).map(row => row.apiName));
    const snapshots = new Map([...holders].map(unit => [unit, lookup(unit)]));
    const builds = matchingBuilds(item, snapshots, known.items);
    if (builds.length) {
      const [best, ...others] = [...tiers].flatMap(tier => {
        const build = builds.find(row => row.tier === tier);
        return build ? [{comp: goal, build}] : [];
      });
      return {status: "match", ...best, alternatives: others};
    }
    const data = [...snapshots.values()];
    if (data.some(row => row.status === "loading")) return {status: "loading"};
    if (data.some(row => row.status === "unavailable")) return {status: "unavailable"};

    const carry = goal.mainChampion?.apiName;
    return known.units.has(carry) ? {status: "carry", unit: carry} : {status: "no-holder"};
  }

  function advise(item, goal, ranked, emblem, lookup, known, stage) {
    if (item === PLACEHOLDER) return {status: "unused"};
    if (!emblem) return adviseGoal(item, goal, lookup, known, stage);

    const ordered = [...ranked].sort((a, b) => compTiers.indexOf(a.guide.tier) - compTiers.indexOf(b.guide.tier)
      || b.fitScore - a.fitScore || a.guide.title.localeCompare(b.guide.title)).map(row => row.guide);
    const references = new Map();
    const bestReference = () => [...tiers].map(tier => references.get(tier)).find(Boolean);
    let unavailable = false;
    const match = primary => {
      const alternatives = [...references.values()].filter(row => row !== primary)
        .sort((a, b) => tiers.indexOf(a.build.tier) - tiers.indexOf(b.build.tier));
      return {status: "match", ...primary, alternatives};
    };
    for (const comp of ordered) {
      const units = new Set(comp.finalComp.map(row => row.apiName).filter(id => known.units.has(id)));
      const snapshots = new Map([...units].map(unit => [unit, lookup(unit)]));
      const data = [...snapshots.values()];
      const builds = matchingBuilds(item, snapshots, known.items);
      for (const build of builds) {
        if (!references.has(build.tier)) references.set(build.tier, {comp, build});
      }
      if (builds.length && recommended(builds[0].tier)) return match(references.get(builds[0].tier));
      unavailable ||= data.some(row => row.status === "unavailable");
      if (data.some(row => row.status === "loading")) {
        const reference = bestReference();
        return reference ? match(reference) : {status: "loading"};
      }
    }
    const fallback = bestReference();
    return fallback ? match(fallback) : {status: unavailable ? "unavailable" : "unused"};
  }

  function loader(fetchBuilds, updated) {
    const entries = new Map();
    const waiting = [];
    let jobs = 0;

    function pump() {
      while (jobs < 4 && waiting.length) {
        const {key, unit, snapshot} = waiting.shift();
        jobs++;
        fetchBuilds(unit, snapshot).then(
          builds => entries.set(key, {status: "ready", builds, expires: Date.now() + 15 * 60_000}),
          () => entries.set(key, {status: "unavailable", expires: Date.now() + 30_000}),
        ).finally(() => {
          jobs--;
          updated();
          pump();
        });
      }
    }

    return (unit, snapshot) => {
      const key = JSON.stringify([snapshot.set, snapshot.patch, unit]);
      const current = entries.get(key);
      if (current && !(current.expires <= Date.now())) return current;
      const pending = {status: "loading"};
      entries.set(key, pending);
      waiting.push({key, unit, snapshot});
      pump();
      return pending;
    };
  }

  return {advise, badge, itemedUnits, loader, recommended, PLACEHOLDER};
})();
if (typeof module !== "undefined") module.exports = ItemAdvisor;
