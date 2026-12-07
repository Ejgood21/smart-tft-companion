"""Build the bundled Carousel view from a checked-out gaming-hub v1 source tree."""
import json
from pathlib import Path
import re
import subprocess
import sys

OUTPUT = Path(__file__).resolve().parents[1] / "companion"
SCREENS = (
    "augment-icon", "icons", "tracker", "item-picker", "settings", "academy", "inventory",
    "meta-live", "meta-reference", "board", "dialogs", "comp-finder", "decision", "augment",
    "anvil", "opener-guidance", "emblem-explorer", "utilities",
)


def replace(text, original, updated):
    if original not in text:
        raise ValueError(f"Carousel source changed near {original[:100]!r}")
    return text.replace(original, updated, 1)


def adapt(name, source):
    if name == "tracker":
        source = replace(source, "const KEY='carousel-tracker-v1';", "const KEY='smart-tft-carousel-v1';")
        source = replace(source, "if(saved)state=OfflineTracker.cleanState(saved);",
                         "if(saved){state=OfflineTracker.cleanState(saved); state.enteredComponents=live.cleanOverrides(saved.enteredComponents); state.enteredCompleted=live.cleanCompleted(saved.enteredCompleted);}")
        source = replace(source, "This is a manual tracker. No live-game connection or API key is used.",
                         "Capture fills in readings on this PC. The same item controls let you correct or record anything capture misses.")
    elif name == "academy":
        source = re.sub(r"el\.textContent=checking\?.*?;\n", "el.textContent='';\n", source)
        source = replace(source, "warning.hidden=checking||Academy.live;", "warning.hidden=true;")
        source = replace(source, "document.getElementById('recipe-freshness').hidden=Academy.live&&s.patch===DATA.patch;",
                         "document.getElementById('recipe-freshness').hidden=true;")
        source = replace(source, "feedback.textContent='Checking live data for this team code…';",
                         "feedback.textContent='';")
        source = replace(source, "    if(listed!==s){", "    reference.hidden=!Academy.live;\n    if(listed!==s){")
    elif name == "board":
        source = replace(source, 'class="board-panel panel"', 'class="board-panel panel" aria-label="Final board"')
    elif name == "comp-finder":
        source = replace(source, 'document.querySelector(\'.plan-queue\').prepend(panel);',
                         """document.querySelector('.plan-queue').prepend(panel);
  const paste=document.createElement('button');paste.id='paste-comp';paste.type='button';
  paste.textContent='Paste a comp';panel.querySelector('.finder-heading').append(paste);
  paste.addEventListener('click',()=>AcademyUI.openImport());""")
        source = replace(source, "const b=e.target.closest('[data-choose-comp]');if(!b)return;",
                         "const b=e.target.closest('[data-choose-comp]')||e.target.closest('.comp-suggestion')?.querySelector('[data-choose-comp]');if(!b||b.disabled||e.target.closest('details'))return;")
    elif name == "utilities":
        source = replace(source, "shortcut('Import a game',()=>AcademyUI.openImport()),",
                         "shortcut('Paste a comp',()=>AcademyUI.openImport()),")
        source = replace(source, "    runChecks,", "    runChecks,\n    shortcut('Diagnostics',()=>location.assign('/status')),")
    elif name == "meta-live":
        source = replace(source, "status.innerHTML=[statusLink,labels,statusText,staleLive?'live returned a stale patch':''].filter(Boolean).join(' · ');",
                         "status.innerHTML=statusLink;")
        source = replace(source, "status.innerHTML=statusLink+' · checking…';", "status.innerHTML=statusLink;")
    elif name == "meta-reference":
        source = re.sub(r"document\.getElementById\('meta-frame'\)\.src\s*=\s*url;", "", source)
    return local_icons(source)


def local_icons(source):
    return (source.replace("https://assets.tftacademy.com/champions/champion_icons/", "/champion-icons/")
                  .replace("https://assets.tftacademy.com/items/", "/item-icons/")
                  .replace("https://assets.tftacademy.com/augments/", "/augment-icons/")
                  .replace("+'.webp'", ""))


def bundled_module(file: Path):
    source = local_icons(file.read_text(encoding="utf-8"))
    if file.stem != "snapshots":
        return source
    # Keep the local MetaTFT reference checks in step with companion/live_data.py.
    source = replace(source, "function metaPatch(overall, items) {", """function numericPatch(label) {
  return label.replace(/[a-z]$/, '');
}

function metaPatch(overall, items) {""")
    source = replace(source, """  const [patch] = latest;
  if (!patch || latest.size !== 1 || builds.size !== 1 || !builds.has(patch)) {""", """  const patch = [...latest].sort().at(-1);
  const base = numericPatch(patch || '');
  if (!base || [...latest, ...builds].some(label => numericPatch(label) !== base) ||
      [...builds].sort().at(-1) !== patch) {""")
    source = replace(source, "  const latestOther = Math.min(...days.filter(row => gamePatch(row) !== patch).map(row => row.day));", """  const base = numericPatch(patch);
  const latestOther = Math.min(...days.filter(row => numericPatch(gamePatch(row)) !== base).map(row => row.day));""")
    source = replace(source, "days.filter(row => gamePatch(row) === patch)", "days.filter(row => numericPatch(gamePatch(row)) === base)")
    return replace(source, "patchId(academyPatch) !== meta.patch", "numericPatch(patchId(academyPatch)) !== numericPatch(meta.patch)")


def main():
    root = Path(sys.argv[1]).resolve()
    app = root / "apps" / "tft"
    src = app / "src"
    revision = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    header = f"Generated from Ejgood21/gaming-hub {revision} by scripts/sync_carousel.py"
    core = json.loads((app / "data/core-items.json").read_text(encoding="utf-8"))
    modules = ",\n".join(f'{json.dumps("./" + file.stem)}: (module, require) => {{\n'
                          f'{bundled_module(file)}\n}}'
                          for file in sorted(src.glob("*.js")))
    screens = "\n".join(adapt(name, (src / "ui" / f"{name}.js").read_text(encoding="utf-8")) for name in SCREENS)
    js = f"""// {header}
(async () => {{
  "use strict";
  const modules = {{
{modules}
  }};
  const loaded = new Map();
  function require(id) {{
    if (!loaded.has(id)) {{
      const module = {{exports: {{}}}};
      loaded.set(id, module);
      modules[id](module, require);
    }}
    return loaded.get(id).exports;
  }}
  const live = window.smartTftCarousel;
  const core = {json.dumps(core, ensure_ascii=False, separators=(",", ":"))};
  const initial = await live.catalog();
  const ACADEMY_BUNDLED = {{patch: "", set: 0, guides: [], champions: [], items: [], augments: []}};
  const META_BUNDLED = {{units: []}};
  const model = require("./model")({{core, academy: ACADEMY_BUNDLED, meta: META_BUNDLED, requireLive: true}});
  const Backup = require("./backup");
  const {{fetchMetaTFT: sourceMeta, fetchMetaEmblem: sourceEmblem}} = require("./snapshots");
  const {{
    DATA, byId, componentOrder, academyTier, Academy, Tracker, OfflineTracker, LootTracker,
    QueueOrder, PivotPlanner, QuickImport, MetaBuilds, CompFinder, DecisionPlanner,
    PlanAdvisor, AugmentAdvisor, EmblemExplorer, OpenerGuidance
  }} = model;
  function refreshLiveData(model, args) {{ return live.refreshCatalog(Academy, args); }}
  function fetchMetaTFT(id, args) {{ return sourceMeta(id, {{...args, fetchJSON: live.fetchMeta}}); }}
  function fetchMetaEmblem(id, patch, args) {{ return sourceEmblem(id, patch, {{...args, fetchJSON: live.fetchMeta}}); }}
  if (initial) live.useCatalog(Academy, initial);
{screens}
  live.attach({{
    Academy, DATA, byId, CompFinder, DecisionPlanner, AugmentAdvisor, Tracker, LootTracker, componentOrder,
    getState: () => state, setState: value => {{ state = value; }},
    render: () => render(), getRender: () => render, setRender: method => {{ render = method; }},
    save: () => save(), getMutate: () => mutate, setMutate: method => {{ mutate = method; }},
    getHistory: () => history, esc,
  }});
}})().catch(error => console.error("Carousel could not start", error));
"""
    (OUTPUT / "carousel.js").write_text(js, encoding="utf-8")
    (OUTPUT / "carousel.css").write_text(f"/* {header} */\n" + (src / "styles.css").read_text(encoding="utf-8"),
                                         encoding="utf-8")


if __name__ == "__main__":
    main()
