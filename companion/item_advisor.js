"use strict";

const ItemAdvisor = (() => {
  const PLACEHOLDER = "TFT_Emblem_CHANGEME";
  const tierIndex = {S: 0, A: 1, B: 2, X: 3};

  function validBuild(build, item, known) {
    return ["S", "A"].includes(build.tier) && build.items.length === 3 && build.items.includes(item)
      && build.items.every(id => id !== PLACEHOLDER && known.has(id));
  }

  function bestBuild(comp, item, snapshots, known) {
    const units = comp.finalComp.map(row => row.apiName).filter(id => snapshots.has(id));
    const candidates = units.flatMap(unit => snapshots.get(unit).builds
      .filter(build => validBuild(build, item, known)).map(build => ({...build, unit})));
    return candidates.sort((a, b) => tierIndex[a.tier] - tierIndex[b.tier]
      || b.games - a.games || a.avg - b.avg || a.unit.localeCompare(b.unit))[0];
  }

  function advise(item, goal, ranked, emblem, lookup, known) {
    if (item === PLACEHOLDER) return {status: "unused"};
    const inspect = comps => {
      for (const comp of comps) {
        const units = new Set(comp.finalComp.map(row => row.apiName).filter(id => known.units.has(id)));
        const snapshots = new Map([...units].map(unit => [unit, lookup(unit)]));
        const data = [...snapshots.values()];
        if (data.some(row => row.status === "loading")) return {status: "loading"};
        if (data.some(row => row.status === "unavailable")) return {status: "unavailable"};
        const build = bestBuild(comp, item, snapshots, known.items);
        if (build) return {status: "match", comp, build};
      }
      return {status: "unused"};
    };

    if (emblem) {
      const ordered = [...ranked].sort((a, b) => tierIndex[a.guide.tier] - tierIndex[b.guide.tier]
        || b.fitScore - a.fitScore || a.guide.title.localeCompare(b.guide.title));
      return inspect(ordered.map(row => row.guide));
    }
    const local = inspect([goal]);
    return local.status === "unused" ? inspect(ranked.filter(row => row.guide.id !== goal.id).map(row => row.guide)) : local;
  }

  function noUse(name, emblem) {
    return `No S/A build uses ${name}${emblem ? " yet this patch." : "."}`;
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

  return {advise, loader, noUse, PLACEHOLDER};
})();
if (typeof module !== "undefined") module.exports = ItemAdvisor;
