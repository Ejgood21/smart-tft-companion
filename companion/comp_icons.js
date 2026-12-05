(function (root) {
  "use strict";

  // Academy's tierlist normally uses the cost associated with the build style.
  // When supplied, the featured champion's cost is what the live card renders.
  const styleCosts = new Map([
    ["1-Cost Reroll", 1],
    ["2-Cost Reroll", 2],
    ["3-Cost Reroll", 3],
    ["4-Cost Fast 8", 4],
    ["Fast 9", 5],
  ]);
  const costColors = new Map([
    [0, "#acacac"],
    [1, "#acacac"],
    [2, "#22c55e"],
    [3, "#0090ff"],
    [4, "#a855f7"],
    [5, "#eab308"],
    [7, "#add8e6"],
  ]);
  const stickers = new Map([
    [1, {label: "New", color: "#ffce00", ink: "#331e06", glyph: "+"}],
    [2, {label: "Rising", color: "#afff00", ink: "#243000", direction: "up"}],
    [3, {label: "Falling", color: "#ff002b", ink: "#1e0006", direction: "down"}],
    [9, {label: "A Tier", color: "#ff6700", ink: "#351500", glyph: "A"}],
    [10, {label: "B Tier", color: "#ffce00", ink: "#331e06", glyph: "B"}],
    [11, {label: "C Tier", color: "#afff00", ink: "#243000", glyph: "C"}],
  ]);
  const escape = text => String(text).replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);

  function border(guide) {
    const styleCost = styleCosts.get(guide.style);
    if (styleCost === undefined) return "#c0c0c0";
    return costColors.get(guide.mainChampion?.cost) ?? costColors.get(styleCost);
  }

  function badge(value) {
    const sticker = stickers.get(value);
    if (!sticker) return "";
    const {label, color, ink, glyph, direction} = sticker;
    const signal = direction ? `<span class="comp-trend ${direction}"></span>` : glyph;
    return `<span class="comp-sticker" role="img" title="${label}" aria-label="${label}" style="--sticker:${color};--sticker-ink:${ink}"><span aria-hidden="true">${signal}</span></span>`;
  }

  function portrait(apiName) {
    return apiName ? `<img src="/champion-icons/${escape(encodeURIComponent(apiName))}" alt="" decoding="async">` : "";
  }

  function featured(apiName, type, name) {
    if (!apiName) return "";
    return `<span class="comp-feature comp-hex" title="${escape(name || apiName)}"><img src="/${type}-icons/${escape(encodeURIComponent(apiName))}" alt="${escape(name || apiName)}" decoding="async"></span>`;
  }

  function render(guide, names = {}) {
    const augment = guide.mainAugment;
    const featuredAugment = augment && !augment.disabled
      ? featured(augment.apiName, "augment", names.augment) : "";
    const featuredItem = featured(guide.mainItem?.apiName, "item", names.item);
    const bottom = featuredAugment || featuredItem
      ? `<span class="comp-features">${featuredAugment}${featuredItem}</span>` : "";
    return `<span class="comp-icon" style="--comp-border:${border(guide)}"><span class="comp-portrait comp-hex">${portrait(guide.mainChampion?.apiName)}</span>${badge(guide.sticker)}${bottom}</span>`;
  }

  if (typeof module !== "undefined") module.exports = {render};
  else {
    root.AcademyCompIcons = {render};
    document.addEventListener("error", event => {
      if (event.target.matches?.(".comp-hex img")) event.target.hidden = true;
    }, true);
  }
})(globalThis);
