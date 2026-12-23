// app.js
//
// UI logic for the static frontend. All simulation happens in worker.js
// (Pyodide); this file only builds controls from the catalog, assembles the
// config object sim_entry.py documents, and renders what comes back.

"use strict";

// ---------------------------------------------------------------------------
// Worker RPC
// ---------------------------------------------------------------------------

// Started by index.html's head script, so its runtime download overlaps Plotly's (a page without it starts its own).
const worker = window.simWorker || new Worker("worker.js");
const pending = new Map();
let nextRpcId = 1;
let bootMs = null;

function rpc(cmd, arg) {
  return new Promise((resolve, reject) => {
    const id = nextRpcId++;
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, cmd, arg });
  });
}

worker.onmessage = (event) => {
  const msg = event.data;
  if (msg.type === "ready") {
    bootMs = msg.bootMs;
    init().catch((err) => showBootError(String((err && err.stack) || err)));
    return;
  }
  if (msg.type === "boot-error") {
    showBootError(msg.error);
    return;
  }
  const entry = pending.get(msg.id);
  if (!entry) return;
  pending.delete(msg.id);
  if (msg.ok) entry.resolve(JSON.parse(msg.data));
  else entry.reject(new Error(msg.error));
};

worker.onerror = (event) => {
  showBootError(event.message || "worker error");
};


function showBootError(text) {
  const boot = document.getElementById("boot-status");
  boot.hidden = false;
  boot.innerHTML =
    "<div>Failed to start the simulator.</div>" +
    '<div class="detail">Check the browser console for the full trace.</div>' +
    '<pre class="error"></pre>';
  boot.querySelector("pre").textContent = text;
}

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------

// The DPS columns (sim_entry.DPS_WINDOWS): average DPS over fights ending in each window; the catalog lists them.
let DPS_WINDOWS = [];
let HEADLINE = null;

// Bonus stats, keyed as sim_entry expects them. Each is rendered beside the
// stat it feeds in the Base stats panel.
const BONUS_FIELDS = {
  ad: { label: "Bonus AD", min: 0, max: 2000 },
  ap: { label: "Bonus AP", min: 0, max: 2000 },
  as: { label: "Bonus AS", min: 0, max: 200 },
  dmgamp: { label: "DmgAmp", min: 0, max: 1000 },
  crit: { label: "Bonus Crit", min: 0, max: 200 },
  critdmg: { label: "CritDmg", min: 0, max: 200 },
  manaregen: { label: "ManaRegen", min: 0, max: 10 },
  mpa: { label: "ManaPerAuto", min: 0, max: 15 },
  hp: { label: "Bonus HP (flat, before % HP)", min: 0, max: 10000 },
};

const state = {
  catalog: null,
  buffMeta: null, // cls -> {name, levels, extra}
  cfg: {
    champ: null,
    level: 1,
    layout: { targets: 2 }, // the number of targets (layout.py); boot reads the default
    takedowns: 0,
    // a table row's own number by class (Hold the Line's units, Comeback Story's Health, Cappa Juice's takedowns):
    // typed into the row's box (rowNameWithInput); a class not here runs at its default
    rowInputs: {},
    // an Emblem row's trait parameter (Jazz's active traits, Illbeats' mix, Ionic Spark's gift) by class, set in the
    // row (owner, 2026-11-20); a class not here runs at the bar's, else the default (sim_entry._emblem_trait)
    rowParams: {},
    bonus: { ad: 0, ap: 0, as: 0, dmgamp: 0, crit: 0, critdmg: 0, manaregen: 0, mpa: 0, hp: 0 },
    stage: "4-1",
    items: ["NoItem", "NoItem", "NoItem"],
    buffs: [], // [cls, level, params]
    enemy: { hp: 1800, armor: 100, mr: 100 },
    stacking: "none", // Enemy stacks (stacking.py, G23): none | keep | reset; boot reads the default
    frame_rate: 30,
    t: 30,
  },
  // Team traits the champion is NOT a member of: cls -> {level, params}.
  // Kept out of cfg.buffs so the buff bar stays the buff bar; merged in by
  // cfgForSlice. params is 0 for an "Is X" flag, which is what the flag
  // means, and the ticked bits for a Flags trait (Heartsteel). Being
  // real entries in cfg.buffs from there on means the Trait slice sweeps
  // their other breakpoints too, same as any hand-picked buff.
  teamBuffs: new Map(),
  ownTraits: new Set(), // the champion's own traits (selectChampion): never removed from the buff bar, only set to 0
  optionalTraits: new Set(), // traits it holds only in some games (Collab's line-ups): offered in + Add
  slice: "Craftable",
  // The Hit panel (sim_entry.run_hits): attack or cast (null: the champion's first), Archangel's seconds (AP list)
  // Archangel's at 10 s by default (owner); replace: the slot a full set of items swaps in the Hit table, default
  // the last (owner, 2026-12-07)
  hit: { mode: null, seconds: 10, radiant: false, explained: null, replace: 2 },
  hitCache: new Map(),
  displayDps: false,
  colorScale: true,
  // Class name -> icon URL, from the per-group index.json files. A row draws
  // art only if its class is in here, so rows without art cost no failed
  // requests.
  icons: new Map(),
  // Class name -> the build's card for that item, augment or trait (sim_entry.get_cards), shown on hover. Reloaded
  // when the build changes; empty if the request fails, which only means no cards.
  cards: new Map(),
  // Lower-cased rich-text tags with a glyph in icons/stats (tools/icons.py), for a card's stat line.
  statIcons: new Set(),
  // icons/traits/tiers.json: {tiers: {cls: {level: tier}}, colours: {...}}.
  traitTiers: null,
  // Which header the table is sorted by. key null = the order sim_entry
  // delivered, which is already the headline window's ratio, descending.
  sort: { key: null, dir: "desc" },
  // Payload for the slice on screen, and per-slice plot selections. Any
  // config change (not a slice change) clears selections.
  current: null,
  currentCfg: null, // the config that produced `current`, for the chart's summary heading
  playhead: null, // the fight viewer's time in seconds (null at 0 s), drawn on the chart as a line
  hoverTime: null, // the time under the pointer while it is over the plot; the line and card go there instead
  selections: new Map(), // slice -> Set(idx)
  cache: new Map(), // config-json -> payload
  gen: 0,
  // The fight viewer's row (viz.js): {slice, extra} by the row's label, so it survives a re-run; none or not in the
  // table = the NoItem row. vizSeconds: the fight's length.
  vizRow: null,
  vizSeconds: 30,
  // Redraws each item slot's tile (icons arrive after boot).
  slotDraws: [],
};

const $ = (id) => document.getElementById(id);

function cfgForSlice(sliceName) {
  const cfg = Object.assign(JSON.parse(JSON.stringify(state.cfg)), {
    slice: sliceName,
  });
  // which of them came from Team Traits: the Trait slice sweeps the others, the Team Traits slice these
  cfg.team = [];
  for (const [cls, pick] of state.teamBuffs) {
    // renderTeamTraits drops any trait that is in the buff bar, so this can
    // only collide in the instant between the two updates. The buff bar's
    // entry wins; a second entry for one class would also give the Trait
    // slice two rows per breakpoint.
    if (!pick || cfg.buffs.some(([c]) => c === cls)) continue;
    cfg.team.push(cls);
    // at 0 it adds nothing to the fight, but is still sent so its Team Traits row ("Swiftstriker") runs
    cfg.buffs.push([cls, Math.max(0, pick.level), pick.params]);
  }
  return cfg;
}

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------

async function init() {
  // Loaded alongside the catalog rather than before it: a missing or stale
  // index just means no icons, never a page that fails to start.
  const icons = loadIcons();
  state.catalog = await rpc("catalog");
  // A form with no portrait of its own (Sona's bands) wears its base champion's (owner, 2026-12-01); Seraphine's
  // forms have their own.
  icons.then(() => {
    for (const c of state.catalog.champions)
      if (c.variantOf && !state.icons.has(c.name) && state.icons.has(c.variantOf))
        state.icons.set(c.name, state.icons.get(c.variantOf));
  });
  DPS_WINDOWS = state.catalog.dpsWindows;
  HEADLINE = state.catalog.headline;
  state.buffMeta = new Map(state.catalog.buffs.map((b) => [b.cls, b]));
  state.itemKinds = new Map(state.catalog.sidebarItems.map((i) => [i.cls, i.kind]));
  // Named explicitly (not left to "newest") so the run cache keys on it.
  state.cfg.build = state.catalog.builds.length ? state.catalog.builds[0].version : null;
  await loadCards();

  buildStaticControls();
  FightViewer.init(rpc, (cls) => state.icons.get(cls), (seconds) => {
    state.playhead = seconds;
    placePlayhead();
  });
  // Plotly's "responsive" only follows window resizes; the chart's box also changes with the layout around it (the
  // heading wrapping, the pane appearing), so follow the box itself.
  new ResizeObserver(() => {
    if (window.Plotly && $("chart").data && !$("chartWrap").hidden) Plotly.Plots.resize($("chart"));
  }).observe($("chartWrap"));
  // Side by side, the chart ends where the DPS table ends (owner, 2026-11-20); the viewer under it takes the rest
  // (style.css, min-width 1321px), keeping at least 240 px. Stacked, the stylesheet's heights stand.
  const wide = window.matchMedia("(min-width: 1321px)");
  const alignChart = () => {
    const plot = $("plotArea");
    if (!wide.matches) {
      plot.style.height = "";
      return;
    }
    const pane = plot.parentElement.getBoundingClientRect();
    const bottom = document.querySelector(".results-wrap").getBoundingClientRect().bottom;
    const height = Math.min(bottom - pane.top - 1, pane.height - 240);
    plot.style.height = Math.max(200, Math.round(height)) + "px";
  };
  new ResizeObserver(alignChart).observe(document.querySelector(".results-wrap"));
  new ResizeObserver(alignChart).observe(document.querySelector(".pane"));
  wide.addEventListener("change", alignChart);
  $("vizRowSel").onchange = () => {
    state.vizRow = { slice: state.slice, extra: $("vizRowSel").value };
    renderResults();
  };
  // Hovering the plot moves the line and its card to the time under the pointer (the same card the viewer's
  // playhead draws; Plotly's own hover is off); leaving it brings back the viewer's time.
  $("chartWrap").addEventListener("pointermove", (event) => {
    const gd = $("chart");
    const xa = gd._fullLayout && gd._fullLayout.xaxis;
    const ya = gd._fullLayout && gd._fullLayout.yaxis;
    let t = null;
    if (xa && ya && gd.data) {
      const box = $("chartWrap").getBoundingClientRect();
      const x = event.clientX - box.left - xa._offset;
      const y = event.clientY - box.top - ya._offset;
      if (x >= 0 && x <= xa._length && y >= 0 && y <= ya._length) t = Math.max(0, xa.p2l(x));
    }
    if (t !== state.hoverTime) {
      state.hoverTime = t;
      placePlayhead();
    }
  });
  $("chartWrap").addEventListener("pointerleave", () => {
    state.hoverTime = null;
    placePlayhead();
  });
  const lengths = state.catalog.defaults.traceSeconds || [30];
  for (const s of lengths) $("vizLength").appendChild(new Option(s + " s", String(s)));
  state.vizSeconds = lengths[0];
  $("vizLength").onchange = () => {
    state.vizSeconds = Number($("vizLength").value);
    updateViz();
  };
  await selectChampion(state.catalog.defaultChampion || state.catalog.champions[0].name, { keepLevel: false });

  $("boot-status").hidden = true;
  $("layout").hidden = false;
}

// ---------------------------------------------------------------------------
// Cards: an item's, augment's or trait's in-game text on hover
// ---------------------------------------------------------------------------

async function loadCards() {
  if (!state.statIcons.size) {
    try {
      const response = await fetch("icons/stats/index.json");
      if (response.ok) state.statIcons = new Set(await response.json());
    } catch (err) {
      // no glyphs: the stat line falls back to the tags' names
    }
  }
  try {
    const cards = await rpc("cards", JSON.stringify({ build: state.cfg.build }));
    state.cards = new Map(Object.entries(cards));
  } catch (err) {
    state.cards = new Map();
  }
}

function cardElement() {
  let el = $("hoverCard");
  if (!el) {
    el = document.createElement("div");
    el.id = "hoverCard";
    el.setAttribute("role", "tooltip");
    el.hidden = true;
    document.body.appendChild(el);
  }
  return el;
}

// Fills the card for a class; false when the build has none (NoItem, a debuff row), so nothing is shown.
// level: a trait row's breakpoint, whose tier line is marked. team: a Team Traits trait, shown as only its team-wide
// half (the card's "team", BuildTrait.team_card) when the build has one.
function fillCard(cls, level, hint, team = false) {
  const card = state.cards.get(cls);
  if (!card) return false;
  const teamCard = team ? card.team : null;
  const el = cardElement();
  el.innerHTML = "";
  const head = document.createElement("div");
  head.className = "card-head";
  const src = state.icons.get(cls);
  if (src && !card.tiers.length) {
    const icon = document.createElement("img");
    icon.src = src;
    icon.alt = "";
    head.appendChild(icon);
  } else if (src) {
    const badge = traitBadge(cls, level);
    if (badge) head.appendChild(badge);
  }
  const title = document.createElement("div");
  title.className = "card-title";
  const name = document.createElement("div");
  name.className = "card-name";
  name.textContent = card.name;
  title.appendChild(name);
  if (card.kind || teamCard) {
    const kind = document.createElement("div");
    kind.className = "card-kind";
    kind.textContent = teamCard ? "Team-wide bonus" : card.kind;
    title.appendChild(kind);
  }
  head.appendChild(title);
  el.appendChild(head);
  const add = (cls_, text) => {
    const div = document.createElement("div");
    div.className = cls_;
    div.textContent = text;
    el.appendChild(div);
    return div;
  };
  // The stat line as the game draws it: each value followed by its stat's glyph, in the glyph's colour.
  const statParts = (line, stats) => {
    for (const [value, tag] of stats) {
      const part = document.createElement("span");
      part.className = "card-stat";
      part.appendChild(document.createTextNode(value));
      const glyph = tag && tag.toLowerCase();
      if (glyph && state.statIcons.has(glyph)) {
        const img = document.createElement("img");
        img.src = `icons/stats/${glyph}.png`;
        img.alt = tag;
        img.title = tag;
        part.appendChild(img);
      } else if (tag) {
        part.appendChild(document.createTextNode(tag));
      }
      line.appendChild(part);
    }
  };
  if (teamCard) {
    // the team-wide half: its sentence, then a line per breakpoint (or per Heartsteel member), the board's marked
    add("card-text", teamCard.text);
    const reached = teamCard.rows.filter((r) => r.threshold != null && level != null && r.threshold <= level).pop();
    for (const row of teamCard.rows) {
      // a breakpoint line is dim until the board reaches it; a line that always applies (a Heartsteel member) isn't
      const line = add("card-tier card-team-row" + (row.threshold == null ? " always" : row === reached ? " active" : ""), "");
      if (row.label) line.appendChild(Object.assign(document.createElement("span"), { className: "card-team-label", textContent: row.label }));
      statParts(line, row.stats);
      if (row.text) line.appendChild(document.createTextNode(row.text));
    }
    if (hint) add("card-hint", hint);
    return true;
  }
  if (card.stats.length) statParts(add("card-stats", ""), card.stats);
  if (card.text) add("card-text", card.text);
  // the simulator's own note on how it works (sim_entry CARD_NOTE): "[Tag] text"
  if (card.note) {
    const note = add("card-note", "");
    note.append(Object.assign(document.createElement("span"), { className: "card-note-tag", textContent: card.note.tag }),
      card.note.text);
  }
  const active = card.tiers.filter((t) => level != null && t.threshold <= level).pop();
  for (const t of card.tiers) richText(add("card-tier" + (t === active ? " active" : ""), ""), t.text);
  if (hint) add("card-hint", hint);
  return true;
}

// A card line with the game's stat tags drawn as their glyphs: "12%AP, 25%AP for Arcanists" -> 12% [AP icon], ...
// A word not in the icon set ("1 Big Shot", "150 Shield") stays text.
function richText(el, text) {
  const re = /(\d+(?:\.\d+)?%?)([A-Za-z]+)/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    const glyph = m[2].toLowerCase();
    if (!state.statIcons.has(glyph)) continue;
    el.appendChild(document.createTextNode(text.slice(last, m.index) + m[1]));
    const img = document.createElement("img");
    img.className = "card-glyph";
    img.src = `icons/stats/${glyph}.png`;
    img.alt = m[2];
    img.title = m[2];
    el.appendChild(img);
    last = m.index + m[0].length;
  }
  el.appendChild(document.createTextNode(text.slice(last)));
}

function placeCard(event) {
  const el = cardElement();
  const pad = 14;
  const { innerWidth: w, innerHeight: h } = window;
  const r = el.getBoundingClientRect();
  let x = event.clientX + pad;
  let y = event.clientY + pad;
  if (x + r.width > w - 8) x = Math.max(8, event.clientX - pad - r.width);
  if (y + r.height > h - 8) y = Math.max(8, event.clientY - pad - r.height);
  el.style.left = x + "px";
  el.style.top = y + "px";
}

// Shows cls's card while the pointer is over target. getLevel/hint are read at each entry, so a re-rendered row
// needs no rebinding. Returns whether the build has a card for cls. cls may be a function, read at each entry
// (an item slot or buff row whose choice changes): then it always binds, and shows a card only when there is one.
function attachCard(target, cls, getLevel = () => null, hint = null, team = false) {
  const which = typeof cls === "function" ? cls : () => cls;
  if (typeof cls !== "function" && !state.cards.has(cls)) return false;
  target.addEventListener("mouseenter", (event) => {
    if (!fillCard(which(), getLevel(), typeof hint === "function" ? hint() : hint, typeof team === "function" ? team() : team)) return;
    cardElement().hidden = false;
    placeCard(event);
  });
  target.addEventListener("mousemove", placeCard);
  target.addEventListener("mouseleave", () => {
    cardElement().hidden = true;
  });
  return true;
}

function hideCard() {
  const el = $("hoverCard");
  if (el) el.hidden = true;
}
// A click re-renders the table and closes menus, which removes the hovered element without a mouseleave; the
// next pointer move over the new row shows its card again.
document.addEventListener("mousedown", hideCard, true);
window.addEventListener("scroll", hideCard, true);

// icons.py writes one directory per group. Class names are unique across the
// modules they come from, so a flat class -> URL map is enough.
const ICON_GROUPS = ["items", "augments", "traits", "champions"];

async function loadIcons() {
  await Promise.all(
    ICON_GROUPS.map(async (group) => {
      try {
        const response = await fetch(`icons/${group}/index.json`);
        if (!response.ok) return;
        for (const cls of await response.json())
          state.icons.set(cls, `icons/${group}/${cls}.png`);
      } catch (err) {
        // No icons for this group; the names still say everything the table
        // needs them to.
      }
    })
  );
  try {
    // Traits alone need a second file: their glyphs are white silhouettes, and
    // the tier a breakpoint sits at is what gives one its colour. icons.py has
    // already resolved level -> tier, so nothing here knows what a breakpoint
    // is -- it looks up the level it is drawing.
    const response = await fetch("icons/traits/tiers.json");
    if (response.ok) state.traitTiers = await response.json();
  } catch (err) {
    // Without it the glyphs still draw, just in the neutral colour.
  }
  // This resolves after the first render (it is deliberately not awaited at
  // boot), so anything that draws an icon has to be told to draw again.
  if (state.catalog) renderTeamTraits();
  if (state.current) renderResults();
  if (state.cfg.champ) {
    renderChampPick();
    for (const draw of state.slotDraws) draw();
    renderBuffRows();
  }
}

// A trait's glyph in a hexagon coloured by the tier that breakpoint sits at,
// which is how the game itself distinguishes them. Falls back to the plain
// glyph when the level has no tier (or tiers.json never loaded), so this is
// never the reason a trait goes unlabelled.
function traitBadge(cls, level) {
  const src = state.icons.get(cls);
  if (!src) return null;
  const badge = document.createElement("span");
  badge.className = "trait-badge";
  const tier = state.traitTiers?.tiers?.[cls]?.[String(level)];
  const colour = tier && state.traitTiers.colours[tier];
  if (colour) {
    badge.style.background = colour;
    badge.dataset.tier = tier;
  }
  const glyph = document.createElement("span");
  glyph.className = "trait-glyph";
  // Masked rather than an <img>: the glyph is white-on-nothing, and a mask
  // lets one file sit on any tier colour without shipping a copy per tier.
  glyph.style.webkitMaskImage = `url("${src}")`;
  glyph.style.maskImage = `url("${src}")`;
  badge.appendChild(glyph);
  return badge;
}

function buildStaticControls() {
  const cat = state.catalog;

  // Mobile drawer (CSS turns all of this on below 900px; on desktop the
  // toggle and backdrop are display:none and the class is inert).
  const toggle = $("sidebarToggle");
  const setSidebar = (open) => {
    document.body.classList.toggle("sidebar-open", open);
    toggle.setAttribute("aria-expanded", String(open));
    toggle.innerHTML = open ? "&times;" : "&#9776;";
  };
  toggle.onclick = () =>
    setSidebar(!document.body.classList.contains("sidebar-open"));
  $("sidebarBackdrop").onclick = () => setSidebar(false);
  document.addEventListener("keydown", (event) => {
    // The picker stops the Escape that closes it, so this only fires once
    // nothing narrower wants the key.
    if (event.key === "Escape") setSidebar(false);
  });

  // Champion: the hidden <select> (the catalog's order: by cost, then name) is
  // what runs; the portrait button opens the grid over it.
  const champSel = $("champ");
  for (const c of cat.champions) champSel.add(new Option(c.label || c.name, c.name));
  hookValue(champSel, renderChampPick);
  champSel.onchange = () => selectChampion(champSel.value, { keepLevel: false });
  $("champPick").onclick = () =>
    Picker.open($("champPick"), {
      title: "Champion",
      compact: true, // fixed narrow columns: portraits close together (owner, 2026-11-30)
      width: 15 * 56 + 14 * 2 + 40, // 15 a row (5 cost, planned included) + padding, border and scrollbar
      groups: champGroups(),
      selected: champForms(champSel.value)[0]?.name ?? champSel.value,
      onPick: (value) => pickInto(champSel, value),
    });

  $("level").onchange = () => {
    state.cfg.level = Number($("level").value);
    renderStars();
    // Re-read the champ's own defaults, but keep what you configured: it is
    // the same champion, so nothing about a star level can make the buffs or
    // target count you picked the wrong ones. Re-seeding here used to throw
    // them away -- setting the level last, after configuring the bar, reset
    // every trait to its first level and every slider to its default.
    selectChampion(state.cfg.champ, { keepLevel: true, keepConfig: true });
  };

  // Client build the numbers come from (newest first). Every champion number
  // depends on it, so a change re-reads the champion like a level change.
  const buildSel = $("build");
  for (const b of cat.builds) buildSel.add(new Option(b.label, b.version));
  buildSel.title = buildSel.value;
  buildSel.onchange = () => {
    state.cfg.build = buildSel.value;
    buildSel.title = buildSel.value;
    loadCards();
    selectChampion(state.cfg.champ, { keepLevel: true, keepConfig: true });
  };

  const stageSel = $("stage");
  for (const s of cat.defaults.stages) stageSel.add(new Option(s, s));
  stageSel.value = cat.defaults.stageDefault;
  stageSel.onchange = () => {
    state.cfg.stage = stageSel.value;
    onConfigChanged();
  };


  // Takedowns this game: Cappa Juice's Hats.
  $("takedowns").onchange = () => {
    state.cfg.takedowns = clampInput($("takedowns"));
    delete state.cfg.rowInputs.CappaJuice; // its row follows the takedowns again until it is typed over
    onConfigChanged();
  };
  selectZeroOnFocus($("takedowns"));

  // Item slots: a tile per slot over a hidden <select>.
  const itemRows = $("itemRows");
  state.slotDraws = [];
  for (let n = 0; n < cat.defaults.numItems; n++) {
    const slot = document.createElement("div");
    slot.className = "item-slot";
    const sel = document.createElement("select");
    sel.hidden = true;
    sel.setAttribute("aria-label", "Item " + (n + 1));
    for (const item of cat.sidebarItems) sel.add(new Option(item.name, item.cls));
    sel.value = "NoItem";
    const tile = document.createElement("button");
    tile.type = "button";
    tile.className = "slot-tile";
    tile.setAttribute("aria-haspopup", "dialog");
    const clear = document.createElement("button");
    clear.type = "button";
    clear.className = "slot-clear";
    clear.innerHTML = "&times;";
    clear.title = "Empty this slot";
    clear.setAttribute("aria-label", "Empty item slot " + (n + 1));
    const draw = () => drawItemTile(tile, clear, sel.value);
    hookValue(sel, draw);
    sel.onchange = () => {
      state.cfg.items[n] = sel.value;
      addEmblemTrait(sel.value);
      onConfigChanged();
    };
    tile.onclick = () =>
      Picker.open(tile, {
        title: "Item " + (n + 1),
        groups: itemGroups(),
        selected: sel.value,
        none: { label: "Empty slot", value: "NoItem" },
        cards: true,
        onPick: (value) => pickInto(sel, value),
      });
    clear.onclick = () => pickInto(sel, "NoItem");
    attachCard(tile, () => sel.value, () => null, "Click to change");
    slot.append(sel, tile, clear);
    itemRows.appendChild(slot);
    state.slotDraws.push(draw);
    draw();
  }
  $("resetItems").onclick = () => {
    state.cfg.items = state.cfg.items.map(() => "NoItem");
    for (const sel of itemRows.querySelectorAll("select")) sel.value = "NoItem";
    onConfigChanged();
  };

  // The number of targets (layout.py): shown only for a champion whose damage depends on it (catalog "area").
  state.cfg.layout = { targets: cat.defaults.layout.targets };
  $("layoutTargets").max = cat.defaults.layout.max;
  $("layoutTargets").value = state.cfg.layout.targets;
  $("layoutTargetsValue").textContent = state.cfg.layout.targets;
  bindSlider("layoutTargets", "layoutTargetsValue", (v) => {
    state.cfg.layout.targets = v;
    renderTargetsSeg();
    onConfigChanged();
  });
  renderTargetsSeg();

  // Enemy stacks (stacking.py): shown only for a champion that builds stacks on enemies (catalog "stacking"); the
  // choice stays when the champion changes
  state.cfg.stacking = cat.defaults.stacking.default;
  renderStackingSeg();

  // A buff row is added by picking its buff, so the bar never holds an empty
  // row that runs the whole table again for nothing.
  $("addBuff").onclick = () => {
    if (state.cfg.buffs.length >= cat.defaults.numBuffs.max) return;
    Picker.open($("addBuff"), {
      title: "Add a buff",
      // what the bar already holds is set in its own row
      groups: buffGroups().map((g) => ({
        ...g,
        entries: g.entries.filter((e) => !state.cfg.buffs.some(([cls]) => cls === e.value)),
      })),
      selected: null,
      cards: true,
      onPick: (value) => {
        if (state.cfg.buffs.some(([cls]) => cls === value)) return;
        state.cfg.buffs = state.cfg.buffs.filter(([cls]) => cls !== "NoBuff");
        state.cfg.buffs.push(defaultBuffTuple(value));
        renderBuffRows();
        onConfigChanged();
      },
    });
  };

  $("addTeamTrait").onclick = () => {
    const choices = teamTraitChoices();
    if (!choices.length) return;
    Picker.open($("addTeamTrait"), {
      title: "Add a team trait",
      cards: "team",
      groups: [{
        label: "Team traits",
        entries: choices.map((t) => ({
          value: t.cls, label: t.name, icon: state.icons.get(t.cls), badge: () => traitBadge(t.cls, t.onLevel),
        })),
      }],
      selected: null,
      onPick: (value) => {
        const trait = choices.find((t) => t.cls === value);
        if (trait) addTeamTrait(trait);
      },
    });
  };

  for (const [id, key] of [
    ["enemyHp", "hp"],
    ["enemyArmor", "armor"],
    ["enemyMr", "mr"],
  ]) {
    const input = $(id);
    input.value = state.cfg.enemy[key];
    sizeInlineNumber(input);
    // Width tracks the digits as they are typed, so the bar reads as a
    // sentence rather than as three boxes with slack in them.
    input.oninput = () => sizeInlineNumber(input);
    input.onchange = () => {
      state.cfg.enemy[key] = clampInput(input);
      sizeInlineNumber(input);
      onConfigChanged();
    };
    selectZeroOnFocus(input);
  }

  // The Hit panel's controls: its hits (drawn by renderHits), Radiants, and Archangel's time (AP list only).
  $("hitRadiant").onchange = () => {
    state.hit.radiant = $("hitRadiant").checked;
    state.hit.explained = null; // other rows: the math box opens on the top one
    runHits(state.gen);
  };
  const hitSeconds = $("hitSeconds");
  hitSeconds.oninput = () => {
    $("hitSecondsValue").textContent = hitSeconds.value + " s";
  };
  hitSeconds.onchange = () => {
    state.hit.seconds = Number(hitSeconds.value);
    runHits(state.gen);
  };
  // The math box takes the width the Hit panel leaves; below 210 px it would only be squeezed text, so it hides.
  const fitHitMath = () => {
    const row = document.querySelector(".hit-row");
    row.classList.toggle("cramped", row.clientWidth - $("hitPanel").offsetWidth - 10 < 210);
  };
  new ResizeObserver(fitHitMath).observe(document.querySelector(".hit-row"));
  new ResizeObserver(fitHitMath).observe($("hitPanel"));

  // No frame-rate control: cfg.frame_rate stays at the 30 the sim expects.
  // Show: DPS | Ratio vs Base (state.displayDps true = the ratio columns, the old checkbox's meaning).
  const modeButtons = [...document.querySelectorAll("#valueMode button")];
  const drawMode = () => {
    for (const btn of modeButtons) {
      const on = (btn.dataset.mode === "ratio") === state.displayDps;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-checked", String(on));
    }
  };
  for (const btn of modeButtons) {
    btn.onclick = () => {
      state.displayDps = btn.dataset.mode === "ratio";
      drawMode();
      renderResults();
    };
  }
  drawMode();

  const colorScale = $("colorScale");
  colorScale.checked = state.colorScale;
  colorScale.onchange = () => {
    state.colorScale = colorScale.checked;
    $("scaleLegend").hidden = !state.colorScale;
    renderResults();
    if (state.hitPayload) renderHits(state.hitPayload);
  };
}

function selectZeroOnFocus(input) {
  // A 0 is a placeholder rather than a value: select it so the next
  // keystroke replaces it, instead of the caret landing beside it and
  // turning a typed 5 into 50. Anything non-zero is a real number the user
  // is more likely adjusting than retyping (an enemy's 100 armor, a bonus
  // already set to 50), so its caret is left where it was clicked.
  let selected = false;
  input.addEventListener("focus", () => {
    selected = Number(input.value) === 0;
    if (selected) input.select();
  });
  // Chromium collapses the selection on the mouseup following the click
  // that moved focus, which would undo the select() above.
  input.addEventListener("mouseup", (event) => {
    if (selected) {
      event.preventDefault();
      selected = false;
    }
  });
}

function sizeInlineNumber(input) {
  input.style.width = Math.max(2, String(input.value).length) + 1 + "ch";
}

function clampInput(input) {
  let v = Number(input.value) || 0;
  if (input.min !== "") v = Math.max(v, Number(input.min));
  if (input.max !== "") v = Math.min(v, Number(input.max));
  input.value = v;
  return v;
}

function bindSlider(id, valueId, onChange) {
  const slider = $(id);
  const label = $(valueId);
  slider.oninput = () => (label.textContent = slider.value);
  slider.onchange = () => {
    label.textContent = slider.value;
    onChange(Number(slider.value));
  };
}

// ---------------------------------------------------------------------------
// Pickers: champions, items and buffs as icon grids
// ---------------------------------------------------------------------------

// Each choice is still a hidden <select>: everything else reads sel.value and
// listens for change, so the tiles are only a skin over the real control.
// hookValue makes an assignment to .value (Clear, the boot default, code
// written later) redraw the skin as well, so no caller has to remember to.
function hookValue(select, onSet) {
  const native = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
  Object.defineProperty(select, "value", {
    configurable: true,
    get() {
      return native.get.call(this);
    },
    set(value) {
      native.set.call(this, value);
      onSet();
    },
  });
}

// What a pick does: set the select and fire the change the page hangs off
// (assigning .value alone fires nothing).
function pickInto(select, value) {
  if (select.value === String(value)) return;
  select.value = String(value);
  select.dispatchEvent(new Event("change"));
}

// The game's shop colours, by cost.
const COST_COLOURS = { 1: "#9aa4b1", 2: "#1fbf6a", 3: "#2b8ef0", 4: "#c25be0", 5: "#f2b33d" };

function costColour(cost) {
  return COST_COLOURS[cost] || "#6c7286";
}

function champMeta(name = state.cfg.champ) {
  return state.catalog.champions.find((c) => c.name === name);
}

function champGroups() {
  const groups = new Map();
  // Planned champions (catalog plannedChampions) sit among the others, greyed out and not selectable (owner,
  // 2026-11-30); the menu's order stays by cost, then name.
  const planned = (state.catalog.plannedChampions || []).map((c) => ({ ...c, planned: true }));
  const all = [...state.catalog.champions, ...planned].sort(
    (a, b) => a.cost - b.cost || (a.label || a.name).toLowerCase().localeCompare((b.label || b.name).toLowerCase())
  );
  for (const c of all) {
    if (c.variantOf) continue; // a form: chosen with the switch beside the stars, not here
    if (!groups.has(c.cost)) {
      groups.set(c.cost, { label: c.cost + " cost", colour: costColour(c.cost), entries: [] });
    }
    groups.get(c.cost).entries.push({
      value: c.name,
      label: c.label || c.name,
      icon: state.icons.get(c.name),
      colour: costColour(c.cost),
      disabled: !!c.planned,
    });
  }
  return [...groups.values()];
}

function itemGroups() {
  const order = ["Craftable", "Artifact", "Radiant", "Emblem"];
  const groups = order.map((kind) => ({ label: kind, entries: [] }));
  for (const item of state.catalog.sidebarItems) {
    const group = groups[order.indexOf(item.kind)];
    if (group) {
      group.entries.push({ value: item.cls, label: item.name, icon: state.icons.get(item.cls), frame: itemFrame(item.cls) });
    }
  }
  return groups;
}

function buffGroups() {
  const groups = { Trait: { label: "Traits", entries: [] }, Augment: { label: "Augments", entries: [] } };
  // A trait is offered to the champion's own members, or to anyone through its emblem: a trait with no emblem
  // does nothing for a non-member here (its team-wide half is the Team Traits panel's) (owner, 2026-11-20); and to a
  // champion that holds it in some games (Collab's line-ups, owner 2026-12-01).
  const emblemTraits = new Set(state.catalog.sidebarItems.map((i) => i.trait).filter(Boolean));
  for (const b of state.catalog.buffs) {
    const group = groups[b.kind];
    if (!group) continue;
    if (b.kind === "Trait" && !state.ownTraits.has(b.cls) && !emblemTraits.has(b.cls)
      && !state.optionalTraits.has(b.cls)) continue;
    // an augment the selected build doesn't hold (no card) would only fail (Zeke's Herald from 19.2b)
    if (b.kind === "Augment" && b.keyed && state.cards.size && !state.cards.has(b.cls)) continue;
    const onLevel = b.levels.find((l) => l > 0) ?? b.levels[0];
    group.entries.push({
      value: b.cls,
      label: b.name,
      icon: state.icons.get(b.cls),
      badge: b.kind === "Trait" ? () => traitBadge(b.cls, onLevel) : null,
    });
  }
  return [groups.Trait, groups.Augment];
}

// The frame the game draws over an artifact's or a radiant's icon (icons/frames, tools/icons.py), or null.
function itemFrame(cls) {
  const kind = state.itemKinds && state.itemKinds.get(cls);
  return kind === "Artifact" || kind === "Radiant" ? kind : null;
}

// An item's icon, inside its frame when it has one.
function itemIcon(src, cls, className) {
  const img = document.createElement("img");
  img.src = src;
  img.alt = "";
  img.loading = "lazy";
  const frame = itemFrame(cls);
  if (!frame) {
    img.className = className;
    return img;
  }
  const wrap = document.createElement("span");
  wrap.className = className + " item-framed";
  wrap.dataset.frame = frame;
  wrap.appendChild(img);
  return wrap;
}

// The art for one tile: a trait's tier badge, else the icon, else initials, so
// nothing ever renders as a blank square.
function tileArt(className, { icon, badge, label, frame }) {
  const art = document.createElement("span");
  art.className = className;
  if (frame && icon) {
    art.classList.add("item-framed");
    art.dataset.frame = frame;
  }
  const b = badge && badge();
  if (b) {
    art.classList.add("is-badge");
    art.appendChild(b);
  } else if (icon) {
    const img = document.createElement("img");
    img.src = icon;
    img.alt = "";
    img.loading = "lazy";
    art.appendChild(img);
  } else {
    art.classList.add("no-icon");
    art.textContent = String(label || "?")
      .split(/\s+/)
      .map((w) => w[0])
      .join("")
      .slice(0, 2);
  }
  return art;
}

// A floating grid of tiles under its control, grouped (by cost, by item kind,
// traits / augments), with a search box that filters as you type. Arrow keys
// move, Enter picks, Escape or a click outside closes.
const Picker = (() => {
  let box = null;
  let anchorEl = null;

  function outside(event) {
    if (!box || box.contains(event.target)) return;
    // a click on the control that opened it closes it (open() sees it closed and stops)
    if (anchorEl && anchorEl.contains(event.target)) {
      anchorEl.dataset.justClosed = "1";
    }
    hide();
  }

  // On a phone the keyboard and the collapsing URL bar resize and scroll the page on their own (a tap on the
  // search box is enough), and closing on those closed every menu as it opened. There only a width change (a
  // rotation) closes it, and page scrolls never do: the box is fixed, and a tap outside still closes it.
  let openWidth = 0;
  const touch = () => window.matchMedia("(pointer: coarse)").matches;

  function onScroll(event) {
    if (box && !box.contains(event.target) && !touch()) hide();
  }

  function onResize() {
    if (window.innerWidth !== openWidth) hide();
  }

  function hide() {
    if (!box) return;
    box.remove();
    box = null;
    document.removeEventListener("mousedown", outside, true);
    window.removeEventListener("resize", onResize);
    window.removeEventListener("scroll", onScroll, true);
    if (anchorEl) anchorEl.setAttribute("aria-expanded", "false");
    anchorEl = null;
  }

  function open(anchor, opts) {
    if (anchor.dataset.justClosed) {
      delete anchor.dataset.justClosed;
      return;
    }
    hide();
    anchorEl = anchor;
    anchor.setAttribute("aria-expanded", "true");

    box = document.createElement("div");
    box.className = opts.compact ? "picker compact" : "picker";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", opts.title);
    const head = document.createElement("div");
    head.className = "picker-head";
    const title = document.createElement("span");
    title.className = "picker-title";
    title.textContent = opts.title;
    const search = document.createElement("input");
    search.type = "search";
    search.className = "picker-search";
    search.placeholder = "Search";
    search.autocomplete = "off";
    search.setAttribute("aria-label", "Search " + opts.title);
    head.append(title, search);
    const pick = (value) => {
      const anchorNow = anchorEl;
      hide();
      opts.onPick(value);
      if (anchorNow && anchorNow.isConnected) anchorNow.focus({ preventScroll: true });
    };
    if (opts.none && opts.selected !== opts.none.value) {
      const none = document.createElement("button");
      none.type = "button";
      none.className = "link-btn";
      none.textContent = opts.none.label;
      none.onclick = () => pick(opts.none.value);
      head.appendChild(none);
    }
    const body = document.createElement("div");
    body.className = "picker-body";
    box.append(head, body);
    document.body.appendChild(box);

    let tiles = [];
    let active = 0;
    const paint = () => {
      tiles.forEach((t, i) => t.el.classList.toggle("active", i === active));
      if (tiles[active]) tiles[active].el.scrollIntoView({ block: "nearest" });
    };
    const render = () => {
      const needle = search.value.trim().toLowerCase();
      body.innerHTML = "";
      tiles = [];
      for (const group of opts.groups) {
        const entries = group.entries.filter(
          (e) => !needle || e.label.toLowerCase().includes(needle) || group.label.toLowerCase().includes(needle)
        );
        if (!entries.length) continue;
        const label = document.createElement("div");
        label.className = "picker-group";
        label.textContent = group.label;
        if (group.colour) label.style.color = group.colour;
        const grid = document.createElement("div");
        grid.className = "picker-grid";
        for (const entry of entries) {
          const tile = document.createElement("button");
          tile.type = "button";
          tile.className = "picker-tile";
          if (entry.value === opts.selected) tile.classList.add("selected");
          const art = tileArt("picker-art", entry);
          if (entry.colour) art.style.borderColor = entry.colour;
          const name = document.createElement("span");
          name.className = "picker-name";
          name.textContent = entry.label;
          tile.append(art, name);
          if (entry.disabled) {
            // shown, not offered: no click, no card, and the arrow keys skip it
            tile.disabled = true;
            tile.classList.add("planned");
            tile.title = entry.label + " (not implemented yet)";
            grid.appendChild(tile);
            continue;
          }
          tile.onclick = () => pick(entry.value);
          const index = tiles.length;
          tile.onmouseenter = () => {
            active = index;
            tiles.forEach((t, i) => t.el.classList.toggle("active", i === active));
          };
          // cards: "team" shows a team trait's team-wide half (the Team Traits + Add picker)
          if (!(opts.cards && attachCard(tile, entry.value, () => null, null, opts.cards === "team"))) tile.title = entry.label;
          tiles.push({ el: tile, value: entry.value });
          grid.appendChild(tile);
        }
        body.append(label, grid);
      }
      if (!tiles.length) {
        const empty = document.createElement("div");
        empty.className = "picker-empty";
        empty.textContent = "No match";
        body.appendChild(empty);
      }
      active = needle ? 0 : Math.max(0, tiles.findIndex((t) => t.value === opts.selected));
      paint();
    };

    // Up and down go to the tile nearest above or below, so the arrows follow
    // the grid however many tiles each row holds.
    const move = (key) => {
      if (!tiles.length) return;
      if (key === "ArrowLeft") active = Math.max(0, active - 1);
      else if (key === "ArrowRight") active = Math.min(tiles.length - 1, active + 1);
      else {
        const here = tiles[active].el.getBoundingClientRect();
        const down = key === "ArrowDown";
        const rows = tiles
          .map((t, i) => ({ i, r: t.el.getBoundingClientRect() }))
          .filter((c) => (down ? c.r.top > here.top + 4 : c.r.top < here.top - 4));
        if (!rows.length) return;
        const top = down ? Math.min(...rows.map((c) => c.r.top)) : Math.max(...rows.map((c) => c.r.top));
        const x = here.left + here.width / 2;
        const next = rows
          .filter((c) => Math.abs(c.r.top - top) < 4)
          .reduce((a, c) =>
            Math.abs(c.r.left + c.r.width / 2 - x) < Math.abs(a.r.left + a.r.width / 2 - x) ? c : a
          );
        active = next.i;
      }
      paint();
    };

    search.oninput = render;
    search.onkeydown = (event) => {
      if (event.key.startsWith("Arrow")) {
        event.preventDefault();
        move(event.key);
      } else if (event.key === "Enter") {
        event.preventDefault();
        if (tiles[active]) pick(tiles[active].value);
      } else if (event.key === "Escape") {
        event.stopPropagation();
        const anchorNow = anchorEl;
        hide();
        if (anchorNow) anchorNow.focus({ preventScroll: true });
      } else if (event.key === "Tab") {
        hide();
      }
    };

    // Below the control, or above it when there is more room there; never
    // wider or taller than the window, and the body scrolls itself.
    const r = anchor.getBoundingClientRect();
    const width = Math.min(opts.width || 600, window.innerWidth - 16);
    box.style.width = width + "px";
    box.style.left = Math.min(Math.max(8, r.left), window.innerWidth - width - 8) + "px";
    const below = window.innerHeight - r.bottom - 14;
    const above = r.top - 14;
    const flip = below < 360 && above > below;
    box.style.maxHeight = Math.max(220, flip ? above : below) + "px";
    if (flip) box.style.bottom = window.innerHeight - r.top + 6 + "px";
    else box.style.top = r.bottom + 6 + "px";

    render();
    // Typing is the quick way in with a mouse; on a phone focusing raises the keyboard over the grid, so the
    // search waits for a tap there.
    if (!touch()) search.focus({ preventScroll: true });
    openWidth = window.innerWidth;
    document.addEventListener("mousedown", outside, true);
    window.addEventListener("resize", onResize);
    window.addEventListener("scroll", onScroll, true);
  }

  return { open, hide };
})();

// An item slot's tile: the item's art and name, or an empty slot.
function drawItemTile(tile, clear, cls) {
  const item = state.catalog.sidebarItems.find((i) => i.cls === cls);
  const empty = !item || cls === "NoItem";
  tile.innerHTML = "";
  tile.classList.toggle("empty", empty);
  clear.hidden = empty;
  const art = empty ? document.createElement("span") : tileArt("slot-art", { icon: state.icons.get(cls), label: item.name, frame: itemFrame(cls) });
  if (empty) {
    art.className = "slot-art slot-plus";
    art.textContent = "+";
  }
  const name = document.createElement("span");
  name.className = "slot-name";
  name.textContent = empty ? "Empty" : item.name;
  tile.setAttribute("aria-label", empty ? "Choose an item" : item.name + ", click to change");
  tile.append(art, name);
}

// A champion with forms (Seraphine) is one menu entry; its forms are the base class and every class naming it in
// variantOf. Returns [base, ...forms] (just [champ] for everyone else).
function champForms(name) {
  const meta = champMeta(name);
  if (!meta) return [];
  const base = meta.variantOf ? champMeta(meta.variantOf) : meta;
  return [base, ...state.catalog.champions.filter((c) => c.variantOf === base.name)];
}

// The bar's champion: portrait in its cost colour and name (the base name when a form switch is beside it).
function renderChampPick() {
  const meta = champMeta($("champ").value);
  if (!meta) return;
  const forms = champForms(meta.name);
  $("headerChamp").textContent = forms.length > 1 ? forms[0].label || forms[0].name : meta.label || meta.name;
  const icon = state.icons.get(meta.name);
  $("champIcon").hidden = !icon;
  if (icon) $("champIcon").src = icon;
  $("champPick").style.setProperty("--cost", costColour(meta.cost));
  renderChampModes(meta, forms);
}

// Which form the champion is in (Seraphine: Indie | Rising Star | Superstar), chosen after picking her. A switch
// keeps the items, buffs and level: only the unit changes.
function renderChampModes(meta, forms) {
  const box = $("champModes");
  box.innerHTML = "";
  box.hidden = forms.length < 2;
  for (const form of forms) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("role", "radio");
    btn.textContent = form.mode || form.label || form.name;
    const on = form.name === meta.name;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-checked", String(on));
    btn.onclick = () => {
      if (on) return;
      $("champ").value = form.name;
      // a form with its own Targets default starts there (Seraphine's Superstar: the whole board, 8)
      if (form.area && form.targetsDefault) state.cfg.layout.targets = form.targetsDefault;
      selectChampion(form.name, { keepLevel: true, keepConfig: true });
    };
    box.appendChild(btn);
  }
}

// Star level: one button per level the champion has, over the hidden select.
function renderStars() {
  const meta = champMeta();
  const box = $("levelStars");
  box.innerHTML = "";
  if (!meta) return;
  for (const level of meta.levels) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "star-btn";
    btn.textContent = "★".repeat(level);
    btn.title = level + " star";
    btn.setAttribute("role", "radio");
    const on = level === state.cfg.level;
    btn.setAttribute("aria-checked", String(on));
    btn.classList.toggle("active", on);
    btn.onclick = () => pickInto($("level"), level);
    box.appendChild(btn);
  }
}

function buildPills(container, values, selected, onPick) {
  container.innerHTML = "";
  for (const v of values) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = v;
    btn.className = String(v) === String(selected) ? "pill active" : "pill";
    btn.onclick = () => {
      for (const b of container.children) b.classList.remove("active");
      btn.classList.add("active");
      onPick(v);
    };
    container.appendChild(btn);
  }
}

// ---------------------------------------------------------------------------
// Champion selection & buff bar
// ---------------------------------------------------------------------------

// The Targets buttons (1 .. max) over the hidden range input, which stays the value: a click sets it and fires its
// change, so everything else (bindSlider, the browser checks) sees one control.
function renderTargetsSeg() {
  const range = $("layoutTargets");
  const seg = $("targetsSeg");
  const max = Number(range.max);
  const min = Number(range.min) || 1; // the champion's floor (Vladimir: 3)
  if (seg.children.length !== max - min + 1 || Number(seg.dataset.min) !== min) {
    seg.innerHTML = "";
    seg.dataset.min = min;
    for (let n = min; n <= max; n++) {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("role", "radio");
      b.textContent = n;
      b.onclick = () => {
        if (range.value === String(n)) return;
        range.value = n;
        range.dispatchEvent(new Event("change"));
      };
      seg.appendChild(b);
    }
  }
  [...seg.children].forEach((b, i) => b.setAttribute("aria-checked", String(i + min === Number(range.value))));
}

// Enemy stacks: one button per mode (stacking.py, ledger G23).
const STACKING_LABELS = {
  none: ["None", "No stacks: the effects that stack on an enemy do nothing."],
  keep: ["Keep", "Stacks are never cleared, as if the enemy never died."],
  reset: [
    "Reset on kill",
    "An enemy's stacks are cleared once the champion's damage to it since the last reset reaches its HP: it died and a fresh enemy takes its place.",
  ],
};

function renderStackingSeg() {
  const seg = $("stackingSeg");
  seg.innerHTML = "";
  for (const mode of state.catalog.defaults.stacking.modes) {
    const [text, title] = STACKING_LABELS[mode] || [mode, ""];
    const b = document.createElement("button");
    b.type = "button";
    b.setAttribute("role", "radio");
    b.dataset.mode = mode;
    b.textContent = text;
    b.title = title;
    b.setAttribute("aria-checked", String(mode === state.cfg.stacking));
    b.onclick = () => {
      if (state.cfg.stacking === mode) return;
      state.cfg.stacking = mode;
      renderStackingSeg();
      onConfigChanged();
    };
    seg.appendChild(b);
  }
}

async function selectChampion(name, { keepLevel, keepConfig = false }) {
  const meta = champMeta(name);
  state.cfg.champ = name;
  if ($("champ").value !== name) $("champ").value = name;  // the bar shows what runs (boot picks a default)
  renderChampPick();
  // hidden too when the count is fixed (Yone: always his target and the 2 near it): a choice that changes nothing
  $("targetsRow").hidden = !meta.area || meta.targetsMin === meta.targetsMax;
  $("stackingRow").hidden = !meta.stacking;
  // each champion's own title (Mel: Blues stacks, Xayah: Flat Armor Reduction, Yuumi: Flat MR Shred; owner, 2026-11-30)
  if (meta.stacking) {
    $("stackingLabel").textContent = meta.stacking;
    $("stackingSeg").setAttribute("aria-label", meta.stacking);
  }
  // its own cap, shape and default (Jhin: a line of 3 behind the target; Kayn: a line of 2, 1 by default): a newly
  // picked champion starts at its default, and a value over the cap comes down to it
  const range = $("layoutTargets");
  range.max = meta.targetsMax || state.catalog.defaults.layout.max;
  range.min = meta.targetsMin || 1;
  if (!keepConfig) state.cfg.layout.targets = meta.targetsDefault || state.catalog.defaults.layout.targets;
  if (!keepConfig) state.hit.mode = state.hit.explained = null; // the Hit panel opens on the champion's default (a Caster's cast)
  if (!keepConfig) state.cfg.rowParams = {}; // Illbeats' mix follows the champion (AD or AP) until set again
  if (state.cfg.layout.targets > Number(range.max)) state.cfg.layout.targets = Number(range.max);
  if (state.cfg.layout.targets < Number(range.min)) state.cfg.layout.targets = Number(range.min);
  range.value = state.cfg.layout.targets;
  $("layoutTargetsValue").textContent = range.value;
  $("targetsRow").title =
    meta.targetsShape === "line"
      ? "The target and the enemies standing in a line behind it, which the champion's piercing shots pass through."
      : meta.targetsShape === "spokes"
        ? "The target, the enemies next to it, and more standing behind those, in line with the target."
        : meta.targetsShape === "star"
          ? "The target and the enemies spread out around it, 2 or more hexes apart, as on a real board."
          : "The target and the enemies next to it, which the champion's area damage hits.";
  renderTargetsSeg();

  const levelSel = $("level");
  levelSel.innerHTML = "";
  for (const l of meta.levels) levelSel.add(new Option(l, l));
  if (keepLevel && meta.levels.includes(state.cfg.level)) {
    levelSel.value = state.cfg.level;
  } else {
    state.cfg.level = meta.levels[0];
    levelSel.value = state.cfg.level;
  }
  renderStars();

  // Minimal config: the default traits must describe the champion itself,
  // not whatever items/buffs are still configured.
  const probe = cfgForSlice(state.slice);
  probe.items = ["NoItem", "NoItem", "NoItem"];
  probe.buffs = [];
  const info = await rpc("champInfo", JSON.stringify(probe));

  // Buff bar: the champion's own traits at their first listed level. No empty
  // rows: + Add opens the picker. Skipped when only the star level moved --
  // see the level handler.
  // the champion's own traits: x in the buff bar sets one to 0 rather than removing it
  const previousOwn = state.ownTraits;
  state.ownTraits = new Set(info.defaultTraits.classNames);
  state.optionalTraits = new Set(info.optionalTraits || []);
  if (keepConfig) {
    // a form switch keeps the setup, but a form with its own trait swaps it (Sona's bands, owner 2026-12-01): the
    // previous form's own traits leave the bar, the new form's join it; shared ones (Seraphine's) stay as set
    const gone = [...previousOwn].filter((c) => !state.ownTraits.has(c));
    const added = info.defaultTraits.classNames.filter((c) => !previousOwn.has(c) && state.buffMeta.has(c)
      && !state.cfg.buffs.some((b) => b[0] === c));
    if (gone.length || added.length) {
      state.cfg.buffs = state.cfg.buffs.filter((b) => !gone.includes(b[0])).concat(added.map(defaultBuffTuple));
      renderBuffRows();
      ensureDefaultTeamTraits(); // a band trait leaving her bar returns to Team Traits (Heartsteel)
    }
  }
  if (!keepConfig) {
    const defaults = info.defaultTraits.classNames.filter((c) => state.buffMeta.has(c));
    state.cfg.buffs = defaults.map(defaultBuffTuple);
    renderBuffRows();
    ensureDefaultTeamTraits();
  }

  onConfigChanged();
}

function defaultBuffTuple(cls) {
  const meta = state.buffMeta.get(cls);
  const params = meta.extra ? meta.extra.Default : 0;
  return [cls, barStart(cls), params];
}

// The level a buff row starts at: an own unique trait's one level; the first of a narrowed box (Heartsteel: 3, no 0:
// owner, 2026-11-19); else the lowest (0, off).
function barStart(cls) {
  const meta = state.buffMeta.get(cls);
  if (alwaysOn(cls)) return onLevel(meta);
  return meta.barLevels ? meta.barLevels[0] : meta.levels[0];
}

// The champion's own unique trait (Composer for Malzahar) is always active: its one level, never 0 (owner,
// 2026-11-19). Anywhere else (Team Traits, another champion's bar) it can still be off.
function alwaysOn(cls) {
  const meta = state.buffMeta.get(cls);
  return Boolean(meta && meta.unique && state.ownTraits.has(cls));
}

function onLevel(meta) {
  return meta.levels.find((l) => l > 0) ?? meta.levels[0];
}

// An emblem makes its holder a member of the trait, so picking one puts the
// trait in the buff bar at its lowest active level. A row that already holds
// the trait keeps its level unless that level is 0 (off). Removing the emblem
// leaves the row alone: the trait may be in the bar for its own sake.
function addEmblemTrait(itemCls) {
  const item = state.catalog.sidebarItems.find((i) => i.cls === itemCls);
  const trait = item && item.trait;
  const meta = trait && state.buffMeta.get(trait);
  if (!meta) return;
  const onLevel = meta.levels.find((l) => l > 0);
  if (onLevel === undefined) return;
  // A 0/1 "Is X" flag: the emblem is the membership.
  const isFlag =
    meta.extra && !meta.extra.Options && meta.extra.Min === 0 && meta.extra.Max === 1;

  const buffs = state.cfg.buffs;
  const existing = buffs.find(([cls]) => cls === trait);
  if (existing) {
    if (existing[1] === 0) existing[1] = onLevel;
    if (isFlag) existing[2] = 1;
  } else {
    const tuple = [trait, onLevel, meta.extra ? meta.extra.Default : 0];
    const free = buffs.findIndex(([cls]) => cls === "NoBuff");
    if (free >= 0) {
      buffs[free] = tuple;
    } else if (buffs.length < state.catalog.defaults.numBuffs.max) {
      buffs.push(tuple);
    } else {
      return;
    }
  }
  renderBuffRows();
}

// An Emblem row's "+": the trait goes in the buff bar at the row's level (addEmblemTrait put it at its lowest).
function setEmblemTraitLevel(itemCls, level, param = null) {
  const item = state.catalog.sidebarItems.find((i) => i.cls === itemCls);
  const entry = item && state.cfg.buffs.find(([cls]) => cls === item.trait);
  if (!entry || (entry[1] === level && (param == null || entry[2] === param))) return;
  entry[1] = level;
  if (param != null) entry[2] = param;
  renderBuffRows();
  onConfigChanged();
}

// One row per buff: its tile (opens the picker to swap it), its level, a
// remove button, and under them its parameter or tick boxes when it has one.
// The buff's own <select> stays in the row, hidden, before the level select.
function renderBuffRows() {
  const container = $("buffRows");
  container.innerHTML = "";
  $("addBuff").hidden = state.cfg.buffs.length >= state.catalog.defaults.numBuffs.max;
  if (!state.cfg.buffs.length) {
    const empty = document.createElement("p");
    empty.className = "empty-note";
    empty.textContent = "No traits or augments. + Add picks one.";
    container.appendChild(empty);
  }
  state.cfg.buffs.forEach((tuple, i) => {
    const row = document.createElement("div");
    row.className = "buff-row";

    const buffSel = document.createElement("select");
    buffSel.hidden = true;
    for (const b of state.catalog.buffs) buffSel.add(new Option(b.name, b.cls));
    buffSel.value = tuple[0];

    const tile = document.createElement("button");
    tile.type = "button";
    tile.className = "buff-tile";
    tile.setAttribute("aria-haspopup", "dialog");

    const levelSel = document.createElement("select");
    levelSel.className = "buff-level";
    levelSel.title = "Level (units of the trait on the board)";
    levelSel.setAttribute("aria-label", "Level");

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "row-remove";
    remove.innerHTML = "&times;";
    remove.title = "Remove";
    remove.setAttribute("aria-label", "Remove buff");

    const paramInput = document.createElement("input");
    paramInput.type = "number";
    // A parameter whose values are names, not a count (Illbeats' mix).
    // The stored value is still the index, so nothing downstream changes --
    // only what the row shows for it.
    const paramSelect = document.createElement("select");
    // A parameter that is a set of yes/no facts (Heartsteel: which members are
    // fielded, and whether this unit is a Bias). Stored as one number, bit i
    // for Flags[i], so the tuple keeps its shape.
    const flagBox = document.createElement("div");
    flagBox.className = "param-flags";
    let flagBits = 0;

    const paramCol = document.createElement("label");
    paramCol.className = "buff-param";
    const paramCaption = document.createElement("span");
    paramCaption.className = "col-label";
    paramCol.append(paramCaption, paramInput, paramSelect);

    const drawTile = () => {
      const meta = state.buffMeta.get(buffSel.value);
      tile.innerHTML = "";
      const isTrait = meta && meta.kind === "Trait";
      tile.appendChild(
        tileArt("buff-art", {
          icon: state.icons.get(buffSel.value),
          badge: isTrait ? () => traitBadge(buffSel.value, Number(levelSel.value) || meta.levels.find((l) => l > 0)) : null,
          label: meta ? meta.name : buffSel.value,
        })
      );
      const name = document.createElement("span");
      name.className = "buff-name";
      name.textContent = meta ? meta.name : buffSel.value;
      tile.appendChild(name);
    };

    const paramValue = (meta) => {
      if (!meta.extra) return 0;
      if (meta.extra.Flags) return flagBits;
      return Number(meta.extra.Options ? paramSelect.value : paramInput.value);
    };

    // Heartsteel's boxes (owner, 2026-11-19): no caption (its title is the tooltip); the members (the first
    // TeamFlags) on one line when they fit, else 2 x 2, never 3 + 1; each other box (Bias) on its own line.
    const fitFlags = () => fitFlagMembers(flagBox);
    new ResizeObserver(fitFlags).observe(flagBox);
    const drawFlags = (meta) => {
      flagBox.innerHTML = "";
      flagBox.title = meta.extra.Title;
      const members = document.createElement("div");
      members.className = "flag-members";
      flagBox.appendChild(members);
      const nMembers = meta.extra.TeamFlags ?? meta.extra.Flags.length;
      const champKey = (champMeta() || {}).key;
      meta.extra.Flags.forEach((name, bit) => {
        const label = document.createElement("label");
        const check = document.createElement("input");
        check.type = "checkbox";
        check.checked = Boolean((flagBits >> bit) & 1);
        // the champion's own box (Ezreal's on Ezreal): always fielded, so ticked and locked (owner, 2026-11-19)
        if (champKey && (meta.extra.FlagKeys || [])[bit] === champKey) {
          check.checked = true;
          check.disabled = true;
          label.title = `${name} always counts itself as fielded`;
        }
        check.onchange = () => {
          flagBits ^= 1 << bit;
          syncRow(false);
          onConfigChanged();
        };
        label.appendChild(check);
        label.appendChild(document.createTextNode(name));
        if (bit < nMembers) members.appendChild(label);
        else {
          // a box past the members (Heartsteel's Bias) is this unit's own choice, not who is fielded: a pill on its
          // own line, emphasised (owner, 2026-11-20)
          label.classList.add("flag-extra");
          if (!label.title && name === "Bias") label.title = "This unit is a Heartsteel Bias: its spell upgrade at Heartsteel (3) and (5)";
          flagBox.appendChild(Object.assign(document.createElement("div"), { className: "flag-line" })).appendChild(label);
        }
      });
      requestAnimationFrame(fitFlags);
    };

    const syncParamColumn = (meta) => {
      const flags = Boolean(meta.extra && meta.extra.Flags);
      flagBox.hidden = !flags;
      if (flags) drawFlags(meta);
      paramCol.hidden = !(meta.extra && !flags);
      paramCaption.textContent = meta.extra ? meta.extra.Title : "";
      const named = Boolean(meta.extra && meta.extra.Options);
      paramInput.hidden = named;
      paramSelect.hidden = !named;
      if (!named) return;
      const previous = paramSelect.value;
      paramSelect.innerHTML = "";
      meta.extra.Options.forEach((name, index) => {
        paramSelect.add(new Option(name, String(index)));
      });
      if ([...paramSelect.options].some((o) => o.value === previous)) {
        paramSelect.value = previous;
      }
    };

    const fillLevels = (meta) => {
      levelSel.innerHTML = "";
      // the champion's own unique trait: only its active level (alwaysOn); a trait that narrows the box (barLevels,
      // Heartsteel: 3 and 7, never 0, owner 2026-11-19) offers only those
      const levels = alwaysOn(buffSel.value) ? [onLevel(meta)] : meta.barLevels || meta.levels;
      for (const l of levels) levelSel.add(new Option(String(l), String(l)));
      // a buff with one level (most augments, an own unique trait) has nothing to choose
      levelSel.style.visibility = levels.length > 1 ? "visible" : "hidden";
    };

    const syncRow = (resetToDefaults) => {
      const meta = state.buffMeta.get(buffSel.value);
      // Rebuilding the options resets the browser's selection, so hold on to
      // it -- otherwise changing the *level* snaps back to the first entry
      // before the config reads it.
      const previousLevel = levelSel.value;
      fillLevels(meta);
      if (resetToDefaults) {
        levelSel.value = barStart(buffSel.value);
        paramInput.value = meta.extra ? meta.extra.Default : 0;
        paramSelect.value = String(meta.extra ? meta.extra.Default : 0);
        flagBits = meta.extra ? meta.extra.Default : 0;
      } else if ([...levelSel.options].some((o) => o.value === previousLevel)) {
        levelSel.value = previousLevel;
      }
      if (meta.extra) {
        paramInput.min = meta.extra.Min;
        paramInput.max = meta.extra.Max;
        paramInput.title = meta.extra.Title;
        paramSelect.title = meta.extra.Title;
      }
      // Before reading the value: for a named parameter this is what fills
      // the options, and reading an empty select gives "".
      syncParamColumn(meta);
      if (resetToDefaults && meta.extra && meta.extra.Options) {
        paramSelect.value = String(meta.extra.Default);
      }
      state.cfg.buffs[i] = [buffSel.value, Number(levelSel.value), paramValue(meta)];
      drawTile();
    };

    buffSel.onchange = () => {
      syncRow(true);
      drawRemove();
      onConfigChanged();
    };
    levelSel.onchange = () => {
      syncRow(false);
      drawRemove();
      onConfigChanged();
    };
    paramInput.onchange = () => {
      clampInput(paramInput);
      syncRow(false);
      onConfigChanged();
    };
    paramSelect.onchange = () => {
      syncRow(false);
      onConfigChanged();
    };
    selectZeroOnFocus(paramInput);
    tile.onclick = () =>
      Picker.open(tile, {
        title: "Buff",
        // the other rows' buffs are left out: one class twice would be set twice
        groups: buffGroups().map((g) => ({
          ...g,
          entries: g.entries.filter(
            (e) => e.value === buffSel.value || !state.cfg.buffs.some(([cls]) => cls === e.value)
          ),
        })),
        selected: buffSel.value,
        cards: true,
        onPick: (value) => pickInto(buffSel, value),
      });
    // The champion's own traits stay in the bar: x turns one to 0 (and hides once it is), as removing it would only
    // hide a trait the champion has (owner, 2026-11-19). Anything else is removed.
    // an own trait whose box has a 0 (× sets it there); one without (Heartsteel) can neither go to 0 nor leave
    const ownTrait = () => state.ownTraits.has(buffSel.value) && [...levelSel.options].some((o) => o.value === "0");
    const pinned = () => state.ownTraits.has(buffSel.value) && !ownTrait();
    const drawRemove = () => {
      const own = ownTrait();
      // an own unique trait has neither a 0 to go to nor a way out of the bar
      remove.style.visibility = (own && levelSel.value === "0") || alwaysOn(buffSel.value) || pinned() ? "hidden" : "";
      remove.title = own ? "Set to 0" : "Remove";
      remove.setAttribute("aria-label", own ? "Set this trait to 0" : "Remove buff");
    };
    remove.onclick = () => {
      if (ownTrait()) {
        levelSel.value = "0";
        syncRow(false);
        drawRemove();
      } else {
        state.cfg.buffs.splice(i, 1);
        renderBuffRows();
      }
      onConfigChanged();
    };
    attachCard(tile, () => buffSel.value, () => Number(levelSel.value), "Click to change");

    // Initial fill from the stored tuple.
    const meta = state.buffMeta.get(tuple[0]);
    fillLevels(meta);
    levelSel.value = String(tuple[1]);
    if (levelSel.value === "") {  // a level the box no longer offers (Heartsteel at 0): its starting level instead
      tuple[1] = barStart(tuple[0]);
      levelSel.value = String(tuple[1]);
    }
    paramInput.value = tuple[2];
    flagBits = tuple[2];
    if (meta.extra) {
      paramInput.min = meta.extra.Min;
      paramInput.max = meta.extra.Max;
      paramInput.title = meta.extra.Title;
      paramSelect.title = meta.extra.Title;
    }
    syncParamColumn(meta);
    paramSelect.value = String(tuple[2]);
    drawTile();
    drawRemove();

    row.append(buffSel, tile, levelSel, remove, paramCol, flagBox);
    container.appendChild(row);
  });
}

// ---------------------------------------------------------------------------
// Team traits ("my team runs this, but this champion isn't one of them")
// ---------------------------------------------------------------------------

function renderTeamTraits() {
  // Team traits (owner, 2026-11-19: like the buff bar): only the ones added are rows; + Add picks another. A trait
  // in the buff bar is configured there with its own level and flag, so it is neither a row nor offered here.
  const container = $("teamTraits");
  const all = state.catalog.teamBuffs || [];
  for (const cls of [...state.teamBuffs.keys()]) {
    if (state.cfg.buffs.some(([c]) => c === cls)) state.teamBuffs.delete(cls);
  }
  const available = teamTraitChoices();
  $("addTeamTrait").hidden = !available.length;
  $("teamTraitsPanel").hidden = !all.length || (!available.length && !state.teamBuffs.size);
  container.innerHTML = "";
  if (!state.teamBuffs.size) {
    const note = document.createElement("p");
    note.className = "empty-note";
    note.textContent = "Traits your board runs that this champion isn't in. + Add picks one.";
    container.appendChild(note);
    return;
  }
  for (const [cls, picked] of state.teamBuffs) {
    const trait = all.find((t) => t.cls === cls);
    if (trait) container.appendChild(teamTraitRow(trait, picked));
  }
}

// Team Traits always starts with Heartsteel, nothing ticked (owner, 2026-11-19): the tick boxes are the panel's
// idea at its plainest. Put back on every champion change unless it is the champion's own trait.
const DEFAULT_TEAM_TRAITS = ["Heartsteel"];

function ensureDefaultTeamTraits() {
  for (const cls of DEFAULT_TEAM_TRAITS) {
    const trait = (state.catalog.teamBuffs || []).find((t) => t.cls === cls);
    if (trait && !state.teamBuffs.has(cls) && !state.cfg.buffs.some(([c]) => c === cls)) {
      state.teamBuffs.set(cls, { level: trait.onLevel, params: 0 });
    }
  }
}

// The team traits + Add can still offer: every one not added and not in the buff bar.
function teamTraitChoices() {
  return (state.catalog.teamBuffs || []).filter(
    (t) => !state.teamBuffs.has(t.cls) && !state.cfg.buffs.some(([c]) => c === t.cls)
  );
}

// A team trait added with + Add: on at its first breakpoint, its question at the default.
function addTeamTrait(trait) {
  // tick boxes start empty (Heartsteel: no member fielded yet); a choice or a count at its default
  const params = trait.options || trait.number ? trait.paramDefault : 0;
  state.teamBuffs.set(trait.cls, { level: trait.onLevel, params });
  onConfigChanged();
}

// One team trait's row: badge and name, its level where the team-wide half steps per breakpoint (Arcanist), x;
// under it whatever it asks: a named choice (Illbeats' mix), a count (Composer's instruments) or tick boxes
// (Heartsteel's fielded members).
function teamTraitRow(trait, picked) {
  const row = document.createElement("div");
  row.className = "buff-row team-row";
  const store = (level, params) => {
    state.teamBuffs.set(trait.cls, { level, params });
    onConfigChanged();
  };
  let { level, params } = picked;

  const tile = document.createElement("span");
  tile.className = "buff-tile team-tile";
  tile.appendChild(tileArt("buff-art", {
    icon: state.icons.get(trait.cls),
    badge: () => traitBadge(trait.cls, level || trait.onLevel),
    label: trait.name,
  }));
  const name = document.createElement("span");
  name.className = "buff-name";
  name.textContent = trait.name;
  tile.appendChild(name);
  attachCard(tile, () => trait.cls, () => level || trait.onLevel, null, true);

  // A non-member gets the same bonus at every breakpoint unless `scales`: then there is no level to ask.
  const levelSel = document.createElement("select");
  levelSel.className = "buff-level";
  levelSel.title = "Level (units of the trait on the board)";
  for (const l of trait.levels) levelSel.add(new Option(String(l), String(l)));
  levelSel.value = String(level);
  levelSel.style.visibility = trait.scales ? "visible" : "hidden";
  levelSel.onchange = () => store(Number(levelSel.value), params);

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "row-remove";
  remove.innerHTML = "&times;";
  remove.title = "Remove";
  remove.setAttribute("aria-label", "Remove " + trait.name);
  remove.onclick = () => {
    state.teamBuffs.delete(trait.cls);
    onConfigChanged();
  };
  row.append(tile, levelSel, remove);

  if (trait.options || trait.number) {
    const line = document.createElement("label");
    line.className = "buff-param";
    const caption = document.createElement("span");
    caption.className = "col-label";
    caption.textContent = trait.paramTitle;
    line.appendChild(caption);
    if (trait.options) {
      const sel = document.createElement("select");
      trait.options.forEach((option, index) => sel.add(new Option(option, String(index))));
      sel.value = String(params);
      sel.onchange = () => store(level, Number(sel.value));
      line.appendChild(sel);
    } else {
      const box = document.createElement("input");
      box.type = "number";
      box.min = trait.number.min;
      if (trait.number.max != null) box.max = trait.number.max;
      box.value = params;
      selectZeroOnFocus(box);
      box.onchange = () => store(level, clampInput(box));
      line.appendChild(box);
    }
    row.appendChild(line);
  }
  if (trait.flags) {
    // the members, laid out as in the buff bar: one line, or 2 x 2 (fitFlagMembers)
    const box = document.createElement("div");
    box.className = "param-flags";
    box.title = trait.paramTitle;
    const members = document.createElement("div");
    members.className = "flag-members";
    box.appendChild(members);
    trait.flags.forEach((flag, bit) => {
      const item = document.createElement("label");
      const tick = document.createElement("input");
      tick.type = "checkbox";
      tick.checked = Boolean((params >> bit) & 1);
      tick.onchange = () => store(level, params ^ (1 << bit));
      item.append(tick, document.createTextNode(flag));
      members.appendChild(item);
    });
    row.appendChild(box);
    new ResizeObserver(() => fitFlagMembers(box)).observe(box);
  }
  return row;
}

// Heartsteel's member boxes (buff bar and Team Traits): one line when they fit, else 2 x 2, never 3 + 1 (owner,
// 2026-11-19).
function fitFlagMembers(box) {
  const members = box.querySelector(".flag-members");
  if (!members || !members.clientWidth) return;
  const boxes = [...members.children];
  const gap = parseFloat(getComputedStyle(members).columnGap) || 0;
  const need = boxes.reduce((w, b) => w + b.offsetWidth, 0) + gap * (boxes.length - 1);
  members.classList.toggle("two-col", need > members.clientWidth + 0.5);
  // the Bias pill's checkbox sits under the last member's (Ezreal's) checkbox (owner, 2026-11-20)
  const last = boxes[boxes.length - 1];
  for (const pill of box.querySelectorAll(".flag-line label.flag-extra")) {
    const tick = (el) => (el.querySelector("input") || el).getBoundingClientRect().left;
    const line = pill.parentElement;
    line.style.paddingLeft = "0px";
    if (last) line.style.paddingLeft = Math.max(0, tick(last) - tick(pill)) + "px";
  }
}

// ---------------------------------------------------------------------------
// Slice options & the run loop
// ---------------------------------------------------------------------------

// Does the setup's damage depend on the top bar's Takedowns? A champion that scales with them (catalog `takedowns`:
// Viego's swords) or a Cappa Juice in a slot (owner, 2026-11-19): the box is highlighted and the Takedowns slice shown.
function usesTakedowns() {
  const meta = champMeta(state.cfg.champ);
  return Boolean((meta && meta.takedowns) || state.cfg.items.includes("CappaJuice"));
}

function renderTakedownsField() {
  const on = usesTakedowns();
  $("takedownsField").classList.toggle("hot", on);
  $("takedownsField").title = on
    ? "Takedowns this game: this setup's damage depends on them (Viego: +1 sword per 8; Cappa Juice: a Hat each). " +
      "The Takedowns tab compares other counts."
    : "Takedowns this game (Cappa Juice's Hats)";
}

function sliceOptions() {
  // With a full item bar only the non-item slices remain; with nothing in Team Traits, no Team Traits slice; the
  // Takedowns slice only when the setup reads them.
  const itemCount = state.cfg.items.filter((i) => i !== "NoItem").length;
  const options = itemCount >= 3 ? ["Trait", "Team Traits", "Augment/Buff", "Takedowns"] : state.catalog.slices.slice();
  return options.filter((o) => (o !== "Team Traits" || state.teamBuffs.size) && (o !== "Takedowns" || usesTakedowns()));
}

function onConfigChanged() {
  // Re-rendered here rather than from renderBuffRows so that picking a trait
  // in the buff bar immediately disables its team-trait row.
  renderTeamTraits();
  state.selections.clear();
  refresh();
}

async function refresh() {
  const gen = ++state.gen;
  const options = sliceOptions();
  if (!options.includes(state.slice)) state.slice = options[0];
  buildPills($("sliceRadio"), options, state.slice, (v) => {
    state.slice = v;
    refresh();
  });

  renderHeader();
  renderTakedownsField();
  renderAskBonus();
  updateStatsPanel(gen);

  const ranCfg = cfgForSlice(state.slice);
  const payload = await runSlice(state.slice, gen, true);
  if (gen !== state.gen || !payload) return;
  state.current = payload;
  state.currentCfg = ranCfg;
  renderResults();
  await runHits(gen);

  // Warm the other slices so radio clicks are cache hits; abandoned as soon
  // as the config changes again.
  for (const name of options) {
    if (gen !== state.gen) return;
    if (name !== state.slice) await runSlice(name, gen, false);
  }
}

async function runSlice(sliceName, gen, showStatus) {
  const key = JSON.stringify(cfgForSlice(sliceName));
  if (state.cache.has(key)) {
    // A cache hit still replaces whatever the last run left on screen -- an
    // old failure must not sit above results that came back fine.
    if (showStatus) setRunStatus(null);
    return state.cache.get(key);
  }
  if (showStatus) setRunStatus("Simulating " + sliceName + "…");
  try {
    const payload = await rpc("run", key);
    if (state.cache.size > 60) state.cache.clear();
    state.cache.set(key, payload);
    if (showStatus && gen === state.gen) setRunStatus(null);
    return payload;
  } catch (err) {
    // Cleared only on success: this used to clear in a finally, which wiped
    // the message the instant it was set, so a run that threw just left the
    // page frozen on its previous results with nothing saying why. The
    // worker hands over a PythonError's JS stack: the Python traceback, then
    // the JS frames ("    at ..."). The last line before those frames is the
    // exception itself, which is what fits on the page.
    console.error("Simulation failed (" + sliceName + "):\n" + err.message);
    const lines = err.message.split("\n").filter((l) => l.trim() && !/^\s+at /.test(l));
    if (showStatus && gen === state.gen) {
      setRunStatus("Simulation failed: " + (lines[lines.length - 1] || "unknown error"));
    }
    return null;
  }
}

// ---------------------------------------------------------------------------
// The Hit panel: one attack or one cast at fixed stats, per item (sim_entry.run_hits, single_hit.py)
// ---------------------------------------------------------------------------

async function runHits(gen) {
  const cfg = Object.assign(cfgForSlice("Craftable"),
    { hitMode: state.hit.mode, hitSeconds: state.hit.seconds, hitRadiant: state.hit.radiant,
      hitReplace: state.hit.replace });
  delete cfg.slice;
  const key = JSON.stringify(cfg);
  let payload = state.hitCache.get(key);
  if (!payload) {
    try {
      payload = await rpc("hits", key);
    } catch (err) {
      console.error("Hit table failed:\n" + err.message);
      return;
    }
    if (state.hitCache.size > 60) state.hitCache.clear();
    state.hitCache.set(key, payload);
  }
  if (gen !== state.gen) return;
  renderHits(payload);
}

function hitIcon(classes) {
  const srcs = classes.map((c) => state.icons.get(c)).filter(Boolean);
  if (!srcs.length) return null;
  if (srcs.length === 1) return itemIcon(srcs[0], classes[0], "row-icon");
  // two items with the same offensive stats (Spear of Shojin / Blue Buff): one icon split on its diagonal
  const wrap = document.createElement("span");
  wrap.className = "row-icon split-icon";
  for (const src of srcs.slice(0, 2)) wrap.appendChild(Object.assign(document.createElement("img"), { src, alt: "" }));
  return wrap;
}

function renderHits(payload) {
  state.hitPayload = payload;
  const modes = payload.modes;
  const seg = $("hitMode");
  seg.hidden = modes.length < 2;
  seg.innerHTML = "";
  for (const mode of modes) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("role", "radio");
    btn.textContent = mode[0].toUpperCase() + mode.slice(1);
    const on = mode === payload.mode;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-checked", String(on));
    btn.onclick = () => {
      state.hit.mode = mode;
      state.hit.explained = null; // a new tab: the math box opens on its top row (owner, 2026-11-20)
      runHits(state.gen);
    };
    seg.appendChild(btn);
  }
  renderHitReplace(payload);
  $("hitWhat").textContent = payload.mode;
  $("hitPer").textContent = payload.per ? `per ${payload.per}` : "";
  $("hitTimeField").hidden = !payload.ap;
  if (payload.ap) {
    // the step is the champion's (Sona: 1 s, Guinsoo's stacks); the notches stay at Archangel's 5 s stacks
    $("hitSeconds").step = payload.secondsStep;
    $("hitTimeLabel").textContent = payload.secondsLabel;
    state.hit.seconds = payload.seconds; // snapped to the step by the worker
    $("hitSeconds").value = payload.seconds;
    $("hitSecondsValue").textContent = payload.seconds + " s";
  }

  const table = $("hitTable");
  table.innerHTML = "";
  const head = table.createTHead().insertRow();
  const what = payload.per ? `a ${payload.per}` : `${payload.mode === "attack" ? "an" : "a"} ${payload.mode}`;
  for (const [label, title] of [
    ["Item", null],
    ["Damage", `Damage of ${what} on every target, after armor/MR, crits averaged`],
    payload.replace
      ? ["÷ Now", `Damage divided by the current items' (${payload.replace.slots[payload.replace.index].label} in its slot)`]
      : ["÷ Base", "Damage divided by the NoItem row's"],
  ]) {
    const th = document.createElement("th");
    th.textContent = label;
    if (title) th.title = title;
    head.appendChild(th);
  }
  const ratios = payload.rows.map((r) => r.ratio);
  const scale = { min: Math.min(...ratios), max: Math.max(...ratios) };
  const body = table.createTBody();
  for (const row of payload.rows) {
    const tr = body.insertRow();
    tr.dataset.cls = row.cls;
    if (row.cls === "NoItem") tr.classList.add("base");
    if (row.current) tr.classList.add("current"); // the items as they are: what the other rows swap out
    const name = tr.insertCell();
    const art = hitIcon(row.icons);
    if (art) name.appendChild(art);
    // with Radiant ticked every row is one: the box and the frames say so, and the names stay short enough to leave
    // the math box beside the table its room
    name.appendChild(document.createTextNode(hitLabel(row, payload)));
    // the item's card on its icon only: the row itself shows its math beside the table (owner, 2026-11-20)
    if (art) attachCard(art, row.cls);
    tr.insertCell().textContent = row.damage.toFixed(1);
    const ratio = tr.insertCell();
    ratio.textContent = row.ratio.toFixed(2);
    if (state.colorScale) shadeCell(ratio, row.ratio, scale);
    // the math beside the table follows the pointer, and stays on the last row pointed at (owner, 2026-11-20)
    tr.addEventListener("mouseenter", () => {
      state.hit.explained = row.cls;
      renderHitMath(payload);
    });
  }
  clampRows(table, "hits");
  renderHitMath(payload);
}

// Phones (owner, 2026-12-01: the tables were far too long there): a table shows its first rows and a "Show all"
// button under it. Rows past the limit get .beyond, which CSS hides only below 900 px, so desktop is unchanged.
// The choice holds across re-renders until toggled back.
const ROWS_ON_PHONE = { results: 8, hits: 6 };
const showAllRows = new Set();

function clampRows(table, key) {
  const limit = ROWS_ON_PHONE[key];
  const rows = table.tBodies[0] ? [...table.tBodies[0].rows] : [];
  rows.forEach((tr, i) => tr.classList.toggle("beyond", i >= limit));
  const open = showAllRows.has(key);
  table.classList.toggle("show-all", open);
  const wrap = table.closest(".table-wrap");
  let btn = wrap.nextElementSibling;
  if (!btn || !btn.classList.contains("more-rows")) {
    btn = document.createElement("button");
    btn.type = "button";
    btn.className = "link-btn more-rows";
    wrap.after(btn);
  }
  btn.hidden = rows.length <= limit;
  btn.textContent = open ? "Show fewer" : `Show all ${rows.length}`;
  btn.onclick = () => {
    if (open) showAllRows.delete(key);
    else showAllRows.add(key);
    clampRows(table, key);
  };
}

// With three items held the Hit table swaps one instead of adding a fourth (sim_entry.run_hits "replace"; owner,
// 2026-12-07): a row of the three items' icons picks the slot, the last by default.
function renderHitReplace(payload) {
  const seg = $("hitReplace");
  seg.hidden = !payload.replace;
  seg.innerHTML = "";
  if (!payload.replace) return;
  seg.appendChild(Object.assign(document.createElement("span"), { className: "hit-replace-label", textContent: "Swap" }));
  payload.replace.slots.forEach((slot, i) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("role", "radio");
    btn.title = `Compare items in place of ${slot.label} (slot ${i + 1})`;
    const src = state.icons.get(slot.cls);
    if (src) btn.appendChild(Object.assign(document.createElement("img"), { src, alt: slot.label }));
    else btn.textContent = String(i + 1);
    const on = i === payload.replace.index;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-checked", String(on));
    btn.onclick = () => {
      state.hit.replace = i;
      state.hit.explained = null;
      runHits(state.gen);
    };
    seg.appendChild(btn);
  });
}

function hitLabel(row, payload) {
  return payload.radiant ? row.label.replace(/^Radiant /, "").replace(/ \/ Radiant /g, " / ") : row.label;
}

// The math of one hit (sim_entry.run_hits "math", single_hit._Recorder.explain), the row under the pointer (by
// default the top row) against Base: damage = before amp x amp x crit x resists, each factor measured on the hit
// itself, so the chain multiplies to the table's ratio. Ratios only, no damage amounts (owner, 2026-11-20).
function renderHitMath(payload) {
  const box = $("hitMath");
  // what the ratios are over: Base, or with three items held the items as they are (the "current" row)
  const ref = payload.reference || "NoItem";
  const base = payload.rows.find((r) => r.cls === ref);
  const row = payload.rows.find((r) => r.cls === state.hit.explained)
    || payload.rows.find((r) => r.cls !== ref && r.cls !== "NoItem") || base;
  for (const tr of document.querySelectorAll("#hitTable tbody tr")) tr.classList.toggle("explained", tr.dataset.cls === row.cls);
  box.innerHTML = "";
  if (!base || !base.math || !row.math) return;
  const b = base.math, m = row.math;
  const solo = row.cls === ref;

  // a title bar as tall as the Hit panel's, so the item's name sits level with the table's header (owner, 2026-11-20)
  const bar = document.createElement("div");
  bar.className = "hit-math-bar";
  bar.style.minHeight = $("hitPanel").querySelector(".hit-bar").offsetHeight + "px";
  bar.appendChild(Object.assign(document.createElement("h2"), { className: "hit-title", textContent: "The math" }));
  box.appendChild(bar);

  const h = document.createElement("h3");
  const art = hitIcon(row.icons);
  if (art) h.appendChild(art);
  h.appendChild(Object.assign(document.createElement("span"), { textContent: solo && !payload.replace ? "Base" : row.label }));
  box.appendChild(h);

  const pct = (v) => `${Math.round(v * 1000) / 10}%`;
  const x = (v) => `×${v.toFixed(2)}`;
  // "AP 100% → 115%", or "AP 100%" when the item leaves it
  const pair = (label, bv, iv, fmt) => `${label} ${fmt(bv)}` + (!solo && fmt(bv) !== fmt(iv) ? ` → ${fmt(iv)}` : "");

  const table = document.createElement("table");
  const body = table.createTBody();
  // a factor's name, what it comes from underneath, and the item's factor over Base's
  const line = (cls, op, label, note, bv, iv) => {
    const tr = body.insertRow();
    if (cls) tr.className = cls;
    const name = tr.insertCell();
    name.appendChild(Object.assign(document.createElement("span"), { className: "op", textContent: op }));
    name.append(label);
    for (const text of [].concat(note || [])) name.appendChild(Object.assign(document.createElement("div"), { className: "why", textContent: text }));
    const ratio = tr.insertCell();
    const r = bv ? iv / bv : 1;
    ratio.textContent = x(r);
    ratio.className = Math.abs(r - 1) < 0.005 ? "same" : r > 1 ? "up" : "down";
  };

  // the stat the hit scales with: AP for an AP champion, AD otherwise, both for a hybrid (Yone)
  const scaling = [];
  if (!payload.ap || payload.both) scaling.push(pair("AD", b.stats.ad, m.stats.ad, (v) => v.toFixed(0)));
  if (payload.ap) scaling.push(pair("AP", b.stats.ap, m.stats.ap, pct));
  line("", "", "Before amp", scaling.join(", "), b.raw, m.raw);
  const amp = (v) => `+${Math.round(v * 1000) / 10}%`;
  line("", "×", "Amp", pair("", b.stats.amp, m.stats.amp, amp).trim(), b.amp, m.amp);
  // the crit average as its formula, Base's and the item's: 1 + crit chance x the extra a crit deals (owner,
  // 2026-11-20: "60% -> 95% for 140% -> 150%" read unclearly). The factor is the hit's own: a hit that can't crit
  // (a spell without Precision among crits that can) pulls it under the formula, and the line says so.
  const critLine = (who, math) => {
    if (math.crit === 1) return `${who}can't crit`;
    const c = math.stats.crit, extra = math.stats.critdmg - 1;
    const formula = 1 + c * extra;
    return `${who}1 + ${pct(c)} crit × ${pct(extra)} bonus = ×${math.crit.toFixed(2)}` + (Math.abs(formula - math.crit) > 0.005 ? " (some hits can't crit)" : "");
  };
  const critNotes = solo || (b.crit === m.crit && b.stats.crit === m.stats.crit && b.stats.critdmg === m.stats.critdmg)
    ? [critLine("", m)] : [critLine(payload.replace ? "Now: " : "Base: ", b), critLine("Item: ", m)];
  line("", "×", "Crit", critNotes, b.crit, m.crit);
  const resist = (math) => Object.entries(math.resists).map(([k, v]) => `${k === "mr" ? "MR" : "Armor"} ${Math.round(v)}`).join(", ");
  const types = m.types.filter((t) => t !== "true");
  const label = types.length === 1 ? (types[0] === "magical" ? "MR" : "Armor") : "Resists";
  const note = resist(b) === resist(m) || solo ? resist(m) : `${resist(b)} → ${resist(m)}`;
  line("", "×", label, note + (m.types.includes("true") ? (note ? ", " : "") + "true damage ignores it" : ""), b.resist, m.resist);
  line("total", "=", "Damage", "", base.damage, row.damage);
  box.appendChild(table);

}

function setRunStatus(text) {
  const el = $("runStatus");
  el.hidden = !text;
  el.textContent = text || "";
}

// ---------------------------------------------------------------------------
// Rendering: header, stats panel
// ---------------------------------------------------------------------------

function renderHeader() {
  // The enemy numbers in the bar are live inputs; only the champion half and
  // the caption are redrawn.
  renderChampPick();
  $("footerCaption").textContent =
    "Simulation computed in your browser" +
    (bootMs != null ? " · engine booted in " + (bootMs / 1000).toFixed(1) + "s" : "");
}

// The stats grid: two cells to a row, each a stat's name, its value as the
// fight starts (the formula on hover) and, where it takes one, the bonus box.
const STAT_CELLS = [
  { id: "ad", label: "AD", bonus: "ad" },
  { id: "as", label: "AS", bonus: "as" },
  { id: "ap", label: "AP", bonus: "ap" },
  { id: "crit", label: "Crit", bonus: "crit" },
  { id: "dmgamp", label: "Amp", bonus: "dmgamp" },
  { id: "critdmg", label: "Crit dmg", bonus: "critdmg" },
  { id: "manaregen", label: "Mana regen", bonus: "manaregen" },
  { id: "mpa", label: "Mana/atk", bonus: "mpa" },
  { id: "hp", label: "HP", bonus: "hp" },
  { id: "mana", label: "Mana" },
  { id: "cast", label: "Cast" },
  { id: "role", label: "Role" },
  { id: "spellcrit", label: "Spell crit" },
];

function buildStatsPanel() {
  const panel = $("statsPanel");
  if (panel.dataset.built) return;
  panel.dataset.built = "1";
  panel.innerHTML = "";
  for (const cell of STAT_CELLS) {
    const el = document.createElement("div");
    el.className = "stat-cell";
    if (cell.bonus) el.dataset.bonus = cell.bonus;
    const label = document.createElement("span");
    label.className = "stat-label";
    label.textContent = cell.label;
    const value = document.createElement("span");
    value.className = "stat-val";
    value.dataset.stat = cell.id;
    el.append(label, value);
    if (cell.bonus) {
      const field = BONUS_FIELDS[cell.bonus];
      const input = document.createElement("input");
      input.type = "number";
      input.min = field.min;
      input.max = field.max;
      input.value = state.cfg.bonus[cell.bonus] ?? 0;
      input.title = field.label;
      input.setAttribute("aria-label", field.label);
      input.onchange = () => {
        state.cfg.bonus[cell.bonus] = clampInput(input);
        onConfigChanged();
      };
      selectZeroOnFocus(input);
      el.appendChild(input);
    } else {
      el.classList.add("no-bonus");
    }
    panel.appendChild(el);
  }
}

// A champion's Stats boxes the user should fill in (catalog askBonus: Neeko's AP from kills) are highlighted, the
// reason on hover (owner, 2026-11-19).
function renderAskBonus() {
  const meta = champMeta(state.cfg.champ);
  const ask = (meta && meta.askBonus) || {};
  for (const el of document.querySelectorAll("#statsPanel .stat-cell[data-bonus]")) {
    const why = ask[el.dataset.bonus];
    el.classList.toggle("ask", Boolean(why));
    const input = el.querySelector("input");
    input.title = why ? `Add ${why}` : BONUS_FIELDS[el.dataset.bonus].label;
  }
}

async function updateStatsPanel(gen) {
  let info;
  try {
    info = await rpc("champInfo", JSON.stringify(cfgForSlice(state.slice)));
  } catch (err) {
    return; // panel is informational; the run's own error reporting suffices
  }
  if (gen !== state.gen) return;
  const s = info.stats;
  const r2 = (v) => Math.round(v * 100) / 100;
  const r3 = (v) => Math.round(v * 1000) / 1000;
  const r4 = (v) => Math.round(v * 10000) / 10000;
  const P = (v) => `${Math.round(v * 1000) / 10}%`; // 0.25 -> 25%, 1.633 -> 163.3%
  const Pts = (v) => `${Math.round(v * 10) / 10}%`; // already in points: 20 -> 20%

  // [value, how it is made] per cell; the formula is the hover text.
  const ad = r2(s.atk.stat * s.bonusAd.stat);
  const excessCrit = Math.max(0, s.crit.stat - 1);
  const critRatio = s.excessCritRatio ?? 0.5;
  const critDmg = s.critDmg.stat + excessCrit * critRatio;
  const values = {
    ad: [ad, s.bonusAd.addMultiplier === 1
      ? `AD ${ad} = ${s.atk.base} × ${r4(s.bonusAd.stat)} AD`
      : `AD ${ad} = ${s.atk.base} × (1 + ${s.bonusAd.addMultiplier} × ${r4(s.bonusAd.add / 100)} AD)`],
    // AP, crit, crit damage and amp read as percentages, the way the game shows them (owner, 2026-11-19); amp is
    // the bonus over 1 (a multiplier of 1.1 is 10%)
    // the total is a fraction (1.2), base and bonus already points of 100 (sim_entry._panel "multiplier": 100, 20)
    ap: [P(s.ap.stat), s.ap.addMultiplier === 1
      ? `AP ${P(s.ap.stat)} = ${Pts(s.ap.base)} + ${Pts(s.ap.add)}`
      : `AP ${P(s.ap.stat)} = ${Pts(s.ap.base)} + ${s.ap.addMultiplier} × ${Pts(s.ap.add)}`],
    dmgamp: [P(s.dmgAmp.stat - 1), `Damage amp ${P(s.dmgAmp.stat - 1)} = ${P(s.dmgAmp.base - 1)} + ${P(s.dmgAmp.add)}`],
    manaregen: [r2(s.manaRegen.stat), `Mana regen ${r2(s.manaRegen.stat)} = ${s.manaRegen.base} + ${r2(s.manaRegen.add)}`],
    as: [r3(s.aspd.stat), `AS ${r3(s.aspd.stat)} = ${s.aspd.base} × (1 + ${Pts(s.aspd.add)})`], // add: percent (_panel "aspd")
    // Crit chance stops at 1; the excess is crit damage instead, at the build's ratio (champion.critDamage), so the
    // panel shows what a hit uses rather than the raw sum.
    crit: [P(Math.min(1, s.crit.stat)), s.crit.stat > 1
      ? `Crit chance 100% (capped): ${P(s.crit.stat)} = ${P(s.crit.base)} + ${P(s.crit.add)}; the ${P(excessCrit)} over 100% is crit damage`
      : `Crit chance ${P(s.crit.stat)} = ${P(s.crit.base)} + ${P(s.crit.add)}`],
    critdmg: [P(critDmg), excessCrit > 0
      ? `Crit damage ${P(critDmg)} = ${P(s.critDmg.base)} + ${P(s.critDmg.add)} + ${P(excessCrit)} excess crit × ${critRatio}`
      : `Crit damage ${P(critDmg)} = ${P(s.critDmg.base)} + ${P(s.critDmg.add)}`],
    mpa: [r2(s.manaPerAttack.stat), `Mana per attack ${r2(s.manaPerAttack.stat)} = ${s.manaPerAttack.base} + ${r2(s.manaPerAttack.add)}`],
    hp: [Math.round(s.hp.stat), s.hp.addMultiplier === 1
      ? `HP ${Math.round(s.hp.stat)} = ${r2(s.hp.base)} + ${r2(s.hp.add)}`
      : `HP ${Math.round(s.hp.stat)} = (${r2(s.hp.base)} + ${r2(s.hp.add)}) × ${r4(s.hp.addMultiplier)}`],
    mana: [`${r2(s.curMana)} / ${r2(s.fullMana)}`, "Starting mana / mana to cast"],
    cast: [`${r3(s.castTime)} s`, "Cast time"],
    role: [s.role, "Role"],
    spellcrit: [s.canSpellCrit ? "yes" : "no", "Whether the spell can crit"],
  };

  buildStatsPanel();
  renderAskBonus();
  // Only the values are rewritten on refresh: the inputs are long-lived, and
  // replacing them would drop whatever is being typed (and the caret).
  for (const el of document.querySelectorAll("#statsPanel .stat-val")) {
    const [value, formula] = values[el.dataset.stat];
    el.textContent = value;
    el.parentElement.title = formula;
  }

  const notes = $("champNotes");
  notes.hidden = !s.notes;
  notes.textContent = s.notes || "";
}

// ---------------------------------------------------------------------------
// Rendering: results table
// ---------------------------------------------------------------------------

function currentSelection() {
  if (!state.selections.has(state.slice)) state.selections.set(state.slice, new Map());
  return state.selections.get(state.slice);
}

// What the chart draws (idx -> colour slot): the rows clicked, or NoItem alone while none is, so the chart always
// has the baseline to look at; the first row plotted replaces it (owner, 2026-11-19). NoItem clicked like any row
// stays with the others.
function plottedSlots() {
  const selection = currentSelection();
  if (selection.size || !state.current) return selection;
  const base = state.current.rows.find((r) => r.extraCls === "NoItem");
  return base ? new Map([[base.idx, BASE_SLOT]]) : selection;
}

// NoItem's line has its own colour, outside the palette (owner, 2026-11-19): the first row plotted over the default
// NoItem line must not take on the colour NoItem just had, so the swap reads as a different line.
const BASE_SLOT = -1;
const BASE_COLOR = "#c3c7d4";

// A plotted row owns its colour slot until it is unplotted. Assigning by
// position instead would repaint every line whenever the table is re-sorted
// or a row above is removed, so the colour would identify a rank rather than
// an item -- and the swatch in the table would drift from the line it names.
function togglePlotted(idx) {
  const selection = currentSelection();
  if (selection.has(idx)) {
    selection.delete(idx);
    return;
  }
  const row = state.current && state.current.rows.find((r) => r.idx === idx);
  if (row && row.extraCls === "NoItem") {
    selection.set(idx, BASE_SLOT);
    return;
  }
  const taken = new Set(selection.values());
  let slot = 0;
  while (taken.has(slot)) slot++;
  selection.set(idx, slot);
}

function seriesColor(slot) {
  return slot === BASE_SLOT ? BASE_COLOR : COLORS[slot % COLORS.length];
}

// The cast columns (catalog castReport, sim_entry "casts"): for each of the first n casts, when it starts and the damage
// it deals, under a "1st cast" group heading; "—" when the fight (sim_entry.CAST_REPORT_SECONDS) holds no such cast.
// Raw values in both Show modes. Sona: the wave's damage on every enemy, after resists (owner, 2026-12-04).
function castColumns(n) {
  const ordinal = (i) => i + 1 + (["st", "nd", "rd"][i] || "th");
  const cols = [];
  for (let i = 0; i < n; i++) {
    const group = ordinal(i) + " cast";
    const cast = (row) => (row.casts && row.casts[i]) || null;
    cols.push({
      label: `${group}: time`,
      head: "Time",
      group,
      groupStart: true,
      lowerBetter: true,
      title: `When the ${group} starts, in seconds from the start of combat`,
      get: (row) => (cast(row) ? cast(row).t : null),
      format: (v) => (v === null ? "—" : v.toFixed(1) + " s"),
    });
    cols.push({
      label: `${group}: damage`,
      head: "Damage",
      group,
      title: `The damage the ${group} deals, every enemy it hits together, after armor and MR (crits averaged)`,
      get: (row) => (cast(row) ? cast(row).dmg : null),
      format: (v) => (v === null ? "—" : v.toLocaleString("en-US")),
    });
  }
  return cols;
}

function renderResults() {
  const payload = state.current;
  if (!payload) return;
  const selection = plottedSlots(); // what the chart draws, NoItem included while it stands in alone

  // "Display DPS" swaps the DPS columns for the ratio columns. Each column is the average over fights ending in
  // its window (sim_entry.DPS_WINDOWS).
  const headline = DPS_WINDOWS.find((w) => w.key === HEADLINE) || DPS_WINDOWS[DPS_WINDOWS.length - 1];
  // The ratio is named for what it is (this row's DPS over NoItem's, in that window), not "Extra DPS": it is not in
  // DPS units, and 1.93 means 93% more. Each header's hover says what the column holds.
  const ratioCol = (w) => ({
    label: "÷ Base " + w.label, // short, as "DPS 10–20 s" beside it: the hover says what it divides (owner, 2026-12-02)
    title: `This row's DPS divided by the base setup's (the NoItem row: nothing added), averaged over fights ending ${w.label} (1.50 = 50% more damage)`,
    get: (row) => row.ratio[w.key],
  });
  const dpsCol = (w) => ({
    label: "DPS " + w.label,
    title: `Average damage per second over fights ending ${w.label}`,
    get: (row) => row.dps[w.key],
  });
  // A champion whose fights turn on its first casts (catalog castReport: Sona, 2; owner, 2026-12-04) gets one DPS
  // column (20-30 s, or its ratio) and then, set apart, each cast's start time and damage (sim_entry "casts")
  const ran = state.currentCfg && champMeta(state.currentCfg.champ);
  const castCount = (ran && ran.castReport) || 0;
  const dpsCols = castCount
    ? [state.displayDps ? ratioCol(headline) : dpsCol(headline)].concat(castColumns(castCount))
    : state.displayDps
      ? DPS_WINDOWS.map(ratioCol)
      : DPS_WINDOWS.map(dpsCol).concat([ratioCol(headline)]);

  // Every column is described the same way, so the header handler is
  // written once.
  const labelCols = [
    {
      label: "Extra",
      text: true,
      get: (row) => row.extra,
      render: (cell, row) => {
        // Decorative (alt ""): the name sits right beside it, so a screen
        // reader announcing the file too would only repeat.
        const art = rowArt(row);
        if (art) cell.appendChild(art);
        // the extra's card on its icon only, as in the Hit table (owner, 2026-11-20); it carries the click's hint
        if (art) {
          const plotted = currentSelection().has(row.idx);
          attachCard(art, row.extraCls, () => row.extraLevel, plotted ? "Click to remove from the chart" : "Click to plot",
                     state.slice === "Team Traits");
        }
        if (row.input) rowNameWithInput(cell, row);
        else cell.appendChild(document.createTextNode(row.extra));
        const add = rowAddButton(row);
        if (add) cell.appendChild(add);
      },
    },
  ];
  const columns = labelCols.concat(dpsCols.map((col) => ({ ...col, shade: true })));

  // Column-wise magnitude scale. Each DPS interval is normalised against its
  // own column, which is the whole point: it answers "what is unusually good
  // *at 10 seconds*", a question a table-wide scale cannot ask because the
  // late columns are numerically larger and would own the top of the ramp.
  const scales = new Map();
  dpsCols.forEach((col) => {
    const values = payload.rows
      .map((row) => col.get(row))
      .filter((v) => v !== null && Number.isFinite(Number(v)))
      .map(Number);
    scales.set(col.label, { min: Math.min(...values), max: Math.max(...values), lowerBetter: !!col.lowerBetter });
  });

  // Sorting is a view concern: the payload is left alone so that clearing the
  // sort returns to the order sim_entry delivered (the headline window's ratio, descending).
  let rows = payload.rows;
  const sortCol = columns.find((col) => col.label === state.sort.key);
  if (sortCol) {
    const dir = state.sort.dir === "asc" ? 1 : -1;
    rows = [...rows].sort((a, b) => {
      const va = sortCol.get(a);
      const vb = sortCol.get(b);
      if (sortCol.text) return dir * String(va).localeCompare(String(vb));
      // a cast that never came sorts last either way
      if (va === null || vb === null) return (va === null) - (vb === null);
      return dir * (Number(va) - Number(vb));
    });
  }

  const table = $("resultsTable");
  table.innerHTML = "";
  const thead = table.createTHead();
  // the cast columns' group row ("1st cast" over its Time and Damage), blank over the columns before them
  if (columns.some((col) => col.group)) {
    const groupRow = thead.insertRow();
    groupRow.className = "col-groups";
    for (let i = 0; i < columns.length; ) {
      const group = columns[i].group;
      let span = 1;
      while (i + span < columns.length && columns[i + span].group === group) span++;
      const th = document.createElement("th");
      th.colSpan = span;
      th.textContent = group || "";
      if (group) th.className = "group-start";
      groupRow.appendChild(th);
      i += span;
    }
  }
  const headRow = thead.insertRow();
  for (const col of columns) {
    const th = sortableHeader(col);
    if (col.groupStart) th.classList.add("group-start");
    headRow.appendChild(th);
  }

  const tbody = table.createTBody();
  const viewed = vizRow();
  for (const row of rows) {
    const tr = tbody.insertRow();
    const slot = selection.get(row.idx);
    if (slot !== undefined) {
      tr.classList.add("plotted");
      // Drives the accent bar on the first cell, so the table's mark and the
      // chart's line are literally the same value.
      tr.style.setProperty("--series", seriesColor(slot));
    }
    tr.tabIndex = 0;
    tr.setAttribute("aria-pressed", slot !== undefined ? "true" : "false");
    // no card or title on the row itself: the icon has the card (labelCols "Extra"), the hint is under the table
    if (row === viewed) tr.classList.add("viewing");
    const toggle = () => {
      togglePlotted(row.idx);
      if (currentSelection().has(row.idx)) {
        // the fight viewer follows the row just plotted
        state.vizRow = { slice: state.slice, extra: row.extra };
      } else if (row === vizRow()) {
        // un-plotting the row on view: show the last plotted row left (NoItem when none is)
        const left = selectedRows();
        state.vizRow = left.length ? { slice: state.slice, extra: left[left.length - 1].row.extra } : null;
      }
      renderResults();
    };
    tr.onclick = toggle;
    tr.onkeydown = (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        toggle();
      }
    };
    for (const col of columns) {
      const cell = tr.insertCell();
      const value = col.get(row);
      if (col.render) col.render(cell, row);
      else if (col.format) cell.textContent = col.format(value);
      else cell.textContent = col.text ? value : formatNumber(value);
      if (col.groupStart) cell.classList.add("group-start");
      if (col.shade && state.colorScale && value !== null) {
        shadeCell(cell, Number(value), scales.get(col.label));
      }
    }
  }
  clampRows(table, "results");

  renderPlot();
  updateViz();
}

// Adding a table row's extra to the setup (owner, 2026-11-19): an item goes in the first empty slot; a trait or
// augment already in the buff bar is set to the row's level and parameter (a trait row is one breakpoint); a team
// trait is set in the Team Traits panel; anything else joins the buff bar. Returns what a click would do, so the
// button can say it (and be off when it can't: slots or bar full, already set).
function rowAddPlan(row) {
  const cls = row.extraCls;
  if (!cls || cls === "NoItem") return null;
  if (cls === "TakedownCount") {  // a Takedowns row: set the top bar's Takedowns to its count
    const n = row.extraParams;
    if (state.cfg.takedowns === n) return { disabled: true, title: `Takedowns is already ${n}` };
    return {
      title: `Set Takedowns to ${n}`,
      run: () => {
        $("takedowns").value = n;
        $("takedowns").onchange();
      },
    };
  }
  if (state.itemKinds.has(cls)) {
    const slot = state.cfg.items.findIndex((i) => i === "NoItem");
    return slot < 0
      ? { disabled: true, title: "The item slots are full" }
      : { title: `Add ${row.extra} to item slot ${slot + 1}`, run: () => {
          pickInto(document.querySelectorAll(".item-slot select")[slot], cls);
          if (row.input && row.input.options) setEmblemTraitLevel(cls, row.input.value, row.input.param ? row.input.param.value : null);
        } };
  }
  const meta = state.buffMeta.get(cls);
  if (!meta) return null;
  const level = row.extraLevel ?? meta.levels.find((l) => l > 0) ?? meta.levels[0];
  // a level the buff bar doesn't offer (Heartsteel 0: the box has only 3 and 7) can't be added
  if (meta.barLevels && !meta.barLevels.includes(level) && !(state.catalog.teamBuffs || []).some((t) => t.cls === cls && !state.cfg.buffs.some(([c]) => c === cls))) return null;
  const params = row.extraParams ?? (meta.extra ? meta.extra.Default : 0);
  const name = meta.name;
  const inBar = state.cfg.buffs.findIndex(([c]) => c === cls);
  if (inBar >= 0) {
    const [, curLevel, curParams] = state.cfg.buffs[inBar];
    if (curLevel === level && curParams === params) return { disabled: true, title: `${name} is already set to this` };
    return {
      title: `Set ${row.extra} in the buff bar`,
      run: () => {
        state.cfg.buffs[inBar] = [cls, level, params];
        renderBuffRows();
        onConfigChanged();
      },
    };
  }
  const team = (state.catalog.teamBuffs || []).some((t) => t.cls === cls);
  if (team) {
    const cur = state.teamBuffs.get(cls);
    if (cur && cur.level === level && cur.params === params) return { disabled: true, title: `${name} is already set to this` };
    return {
      title: `Set ${row.extra} in Team Traits`,
      run: () => {
        state.teamBuffs.set(cls, { level, params });
        renderTeamTraits();
        onConfigChanged();
      },
    };
  }
  if (state.cfg.buffs.length >= state.catalog.defaults.numBuffs.max) return { disabled: true, title: "The buff bar is full" };
  return {
    title: `Add ${row.extra} to the buff bar`,
    run: () => {
      state.cfg.buffs.push([cls, level, params]);
      renderBuffRows();
      onConfigChanged();
    },
  };
}

// A row whose result hangs on a number of its own reads "Hold the Line ([7] units)", the number a box: typing in it
// reruns the slice with that number for that row (cfg.rowInputs; sim_entry._row_input) (owner, 2026-11-19).
// An Emblem row's trait parameter beside its level (owner, 2026-11-20): a dropdown for a named choice ("All AD",
// "1st (0 s)"), a number box for a count ("[5] active traits"). Changing it reruns the slice (cfg.rowParams).
function emblemParamControl(row) {
  const p = row.input.param;
  const keep = (el) => {
    for (const type of ["click", "pointerdown", "keydown"]) el.addEventListener(type, (event) => event.stopPropagation());
    return el;
  };
  const set = (v) => {
    if (v === p.value) return;
    state.cfg.rowParams[row.extraCls] = v;
    refresh();
  };
  if (p.options) {
    const pick = keep(document.createElement("select"));
    pick.className = "row-input row-select";
    pick.title = p.title;
    pick.setAttribute("aria-label", `${row.input.name}: ${p.title}`);
    // the choice alone ("All AD", not "Mix: All AD"): the prefix widened the name column past the table (owner, 2026-12-02);
    // the dropdown's hover and label still name it
    p.options.forEach((label, i) => pick.add(new Option(label, String(i), false, i === p.value)));
    pick.onchange = () => set(Number(pick.value));
    return pick;
  }
  const wrap = document.createElement("span");
  const box = keep(document.createElement("input"));
  box.type = "number";
  box.className = "row-input";
  box.min = p.min;
  box.max = p.max;
  box.value = p.value;
  box.title = p.title;
  box.setAttribute("aria-label", `${row.input.name}: ${p.title}`);
  sizeInlineNumber(box);
  box.oninput = () => sizeInlineNumber(box);
  box.onchange = () => set(clampInput(box));
  box.addEventListener("keydown", (event) => { if (event.key === "Enter") box.blur(); });
  box.addEventListener("focus", () => box.select());
  wrap.append(box, " " + p.title.toLowerCase());
  return wrap;
}

function rowNameWithInput(cell, row) {
  const { value, min, max, template, title, options } = row.input;
  const [before, after] = template.split("{}");
  const suffix = " (" + before + value + after + ")";
  const name = row.input.name || (row.extra.endsWith(suffix) ? row.extra.slice(0, -suffix.length) : row.extra);
  if (options) {
    // an Emblem row's trait level, "Beach Pop Emblem ([3])": the trait's levels as a dropdown (owner, 2026-11-20)
    const pick = document.createElement("select");
    pick.className = "row-input row-select";
    pick.title = title;
    pick.setAttribute("aria-label", `${name}: ${title}`);
    for (const level of options) pick.add(new Option(String(level), String(level), false, level === value));
    for (const type of ["click", "pointerdown", "keydown"]) pick.addEventListener(type, (event) => event.stopPropagation());
    pick.onchange = () => {
      state.cfg.rowInputs[row.extraCls] = Number(pick.value);
      refresh();
    };
    cell.append(name + " ", pick); // no parentheses around the dropdown (owner, 2026-11-20)
    if (row.input.param) cell.append(" ", emblemParamControl(row));
    return;
  }
  const box = document.createElement("input");
  box.type = "number";
  box.className = "row-input";
  box.min = min;
  box.max = max;
  box.value = value;
  box.title = title;
  box.setAttribute("aria-label", `${name}: ${title}`);
  sizeInlineNumber(box);
  const commit = () => {
    const v = clampInput(box);
    sizeInlineNumber(box);
    if (v === value) return;
    state.cfg.rowInputs[row.extraCls] = v;
    refresh(); // the rows keep their places (idx), so what is plotted stays plotted
  };
  // never above the max as typed: 150 Health shows 100 (owner, 2026-11-19: "65 units")
  box.oninput = () => {
    if (box.value !== "" && Number(box.value) > max) box.value = max;
    sizeInlineNumber(box);
  };
  // the row toggles its plot on click and on Enter / Space: typing in the box must do neither
  for (const type of ["click", "pointerdown", "keydown"]) box.addEventListener(type, (event) => event.stopPropagation());
  box.addEventListener("keydown", (event) => {
    if (event.key === "Enter") box.blur();
    // a one-digit box (Hold the Line's 0-7): each digit is the new value, at once
    else if (max < 10 && /^[0-9]$/.test(event.key)) {
      event.preventDefault();
      box.value = event.key;
      commit();
    }
  });
  box.onchange = commit;
  // the whole number is selected on focus, so typing replaces it rather than appending to it
  let picked = false;
  box.addEventListener("focus", () => {
    box.select();
    picked = true;
  });
  box.addEventListener("mouseup", (event) => {
    if (picked) event.preventDefault(); // Chromium collapses the selection on the click's mouseup
    picked = false;
  });
  cell.append(name + " (" + before, box, after + ")");
}

// The "+" at the end of a row's name: adds the row's extra to the setup (rowAddPlan); its click doesn't plot the row.
function rowAddButton(row) {
  const plan = rowAddPlan(row);
  if (!plan) return null;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "row-add";
  btn.textContent = "+";
  btn.title = plan.title;
  btn.setAttribute("aria-label", plan.title);
  btn.disabled = !!plan.disabled;
  btn.onclick = (event) => {
    event.stopPropagation();
    if (plan.run) plan.run();
  };
  btn.onkeydown = (event) => event.stopPropagation(); // Enter / Space on it must not toggle the row
  return btn;
}

// The row the fight viewer shows: the one clicked last, if this table has it, else NoItem.
function vizRow() {
  const payload = state.current;
  if (!payload) return null;
  const want = state.vizRow;
  const picked = want && want.slice === state.slice ? payload.rows.find((r) => r.extra === want.extra) : null;
  return picked || payload.rows.find((r) => r.extraCls === "NoItem") || payload.rows[0] || null;
}

// The viewer's row picker: the plotted rows (in legend order), plus the row on view if it isn't plotted (NoItem
// before anything is). Its edge wears the row's line colour; the row's own art sits beside it.
function renderVizPicker(row) {
  const sel = $("vizRowSel");
  const entries = selectedRows();
  const options = entries.map(({ row: r, slot }) => ({ row: r, slot }));
  if (row && !options.some((o) => o.row === row)) options.unshift({ row, slot: null });
  sel.innerHTML = "";
  for (const o of options) sel.add(new Option(o.row.extra, o.row.extra));
  sel.value = row ? row.extra : "";
  sel.disabled = options.length < 2;
  const chosen = options.find((o) => o.row === row);
  sel.style.borderLeftColor = chosen && chosen.slot != null ? seriesColor(chosen.slot) : "";
  const art = $("vizRowArt");
  art.innerHTML = "";
  if (row) {
    const node = rowArt(row);
    if (node) art.appendChild(node);
  }
}

// A row's art, as the table's first column draws it: a trait's badge at the row's level, else the icon (framed for
// artifacts and radiants), else nothing.
function rowArt(row, className = "row-icon") {
  if (state.traitTiers?.tiers?.[row.extraCls]) return traitBadge(row.extraCls, row.extraLevel);
  const src = state.icons.get(row.extraCls);
  return src ? itemIcon(src, row.extraCls, className) : null;
}

function updateViz() {
  const row = vizRow();
  renderVizPicker(row);
  if (!row) return;
  const cfg = Object.assign(cfgForSlice(state.slice), { row: row.idx, seconds: state.vizSeconds });
  const champ = state.catalog.champions.find((c) => c.name === state.cfg.champ);
  FightViewer.load(JSON.stringify(cfg), {
    label: row.extra,
    champLabel: champ ? champ.label || champ.name : state.cfg.champ,
    level: state.cfg.level,
  });
}

function sortableHeader(col) {
  const th = document.createElement("th");
  th.className = "sortable";
  th.textContent = col.head || col.label; // head: a shorter text under a group heading (the cast columns' "Time")
  if (col.title) th.title = col.title;

  const active = state.sort.key === col.label;
  if (active) {
    th.classList.add("sorted");
    // Screen readers get the state from aria-sort; the arrow is for everyone
    // else. Kept in its own span so it can't be picked up as cell text.
    th.setAttribute("aria-sort", state.sort.dir === "asc" ? "ascending" : "descending");
    const arrow = document.createElement("span");
    arrow.className = "sort-arrow";
    arrow.textContent = state.sort.dir === "asc" ? " ▲" : " ▼";
    th.appendChild(arrow);
  }

  th.onclick = () => {
    if (state.sort.key === col.label) {
      state.sort = { key: col.label, dir: state.sort.dir === "desc" ? "asc" : "desc" };
    } else {
      // Numbers open with the best row first; names open A to Z.
      state.sort = { key: col.label, dir: col.text ? "asc" : "desc" };
    }
    renderResults();
  };
  return th;
}

// Sequential fill: one hue, the page surface at the column's minimum rising
// to blue step 500 at its maximum. Step 500 is where the ramp stops because
// it is the brightest step that still carries #fafafa text at 4.5:1 (5.17:1;
// step 450 is 4.23:1, which fails), and it clears 3:1 against the surface, so
// every cell stays readable without ever flipping the ink colour. Painting
// with alpha over the surface *is* the ramp -- rgba(37,106,191,1) is exactly
// #256abf -- which keeps the steps monotone by construction.
const SCALE_RGB = "37, 106, 191";

function shadeCell(cell, value, scale) {
  if (!Number.isFinite(value)) return;
  const span = scale.max - scale.min;
  // A column with no spread carries no information to encode; leave it bare
  // rather than painting every cell the same shade. A time column is darkest at its earliest (lowerBetter).
  const t = span > 0 ? (scale.lowerBetter ? scale.max - value : value - scale.min) / span : 0;
  cell.style.backgroundColor = "rgba(" + SCALE_RGB + ", " + t.toFixed(3) + ")";
  // no rank tooltip (owner, 2026-11-19): it popped up over the row's own hover card
}

function formatNumber(v) {
  if (typeof v !== "number") return String(v);
  return Number.isInteger(v) ? String(v) : v.toFixed(2);
}

// ---------------------------------------------------------------------------
// Rendering: the damage chart
// ---------------------------------------------------------------------------

const COLORS = [
  "#4cc9f0", "#f72585", "#ffd166", "#80ed99", "#f8961e",
  "#56cfe1", "#b8f2e6", "#ffcad4", "#c77dff", "#72efdd",
];
const FONT_COLOR = "#EAEAEA";
const GRID_COLOR = "rgba(255,255,255,0.12)";

function selectedRows() {
  const payload = state.current;
  if (!payload) return [];
  const selection = plottedSlots();
  const byIdx = new Map(payload.rows.map((row) => [row.idx, row]));
  // Ordered by slot, i.e. by when each row was added, so the legend doesn't
  // reshuffle when the table is sorted.
  return [...selection.entries()]
    .sort((a, b) => a[1] - b[1])
    .map(([idx, slot]) => ({ row: byIdx.get(idx), slot }))
    .filter((entry) => entry.row);
}

// How each bonus box reads in the chart heading (sim_entry applies ad, as, dmgamp, crit, critdmg as percents).
const BONUS_SUMMARY = {
  ad: (v) => `+${v}% AD`,
  ap: (v) => `+${v} AP`,
  as: (v) => `+${v}% AS`,
  dmgamp: (v) => `+${v}% Amp`,
  crit: (v) => `+${v}% Crit`,
  critdmg: (v) => `+${v}% Crit dmg`,
  manaregen: (v) => `+${v} Mana regen`,
  mpa: (v) => `+${v} Mana/atk`,
  hp: (v) => `+${v} HP`,
};

// Each bonus box's glyph in icons/stats (the client's rich-text icon tags, lower-cased) and whether it reads as a %.
const BONUS_GLYPHS = {
  ad: { glyph: "ad", pct: true, name: "AD" },
  ap: { glyph: "ap", pct: false, name: "AP" },
  as: { glyph: "as", pct: true, name: "AS" },
  dmgamp: { glyph: "damageamp", pct: true, name: "Amp" },
  crit: { glyph: "critchance", pct: true, name: "Crit" },
  critdmg: { glyph: "critdmg", pct: true, name: "Crit dmg" },
  manaregen: { glyph: "manaregen", pct: false, name: "Mana regen" },
  mpa: { glyph: "mana", pct: false, name: "Mana/atk" },
  hp: { glyph: "health", pct: false, name: "HP" },
};

// The chart's and the viewer's headings: the setup every row shares, in pictures. The champion's portrait with its
// stars on it, its items, each active trait's badge with its level, augments, and the stat bonuses typed in. Drawn
// from the config that produced the table, so it never runs ahead of the lines under it.
// A Team Traits trait whose tick boxes name the members fielded (Heartsteel) does nothing with none ticked, so the
// headings don't picture it (owner, 2026-11-19). In the buff bar the champion is a member and counts itself.
function idleTeamFlags(cfg, cls, params) {
  const meta = state.buffMeta.get(cls);
  const extra = meta && meta.extra;
  if (!extra || !extra.Flags || !(cfg.team || []).includes(cls)) return false;
  const members = (1 << (extra.TeamFlags ?? extra.Flags.length)) - 1;
  return ((params || 0) & members) === 0;
}

function renderPlotSummary() {
  renderSetupSummary($("plotSummary"));
  renderSetupSummary($("vizSetup"));
}

function renderSetupSummary(box) {
  box.innerHTML = "";
  const cfg = state.currentCfg;
  if (!cfg) return;
  const add = (node, title) => {
    if (title) node.title = title;
    box.appendChild(node);
    return node;
  };
  const img = (src, cls) => {
    const i = document.createElement("img");
    i.src = src;
    i.alt = "";
    i.className = cls;
    return i;
  };

  const meta = champMeta(cfg.champ);
  const champ = document.createElement("span");
  champ.className = "ps-champ";
  champ.style.setProperty("--cost", costColour(meta?.cost));
  const portrait = state.icons.get(cfg.champ);
  if (portrait) champ.appendChild(img(portrait, "ps-portrait"));
  else champ.appendChild(Object.assign(document.createElement("span"), { className: "ps-portrait no-icon", textContent: cfg.champ.slice(0, 2) }));
  const stars = document.createElement("span");
  stars.className = "ps-stars";
  stars.textContent = "★".repeat(cfg.level);
  champ.appendChild(stars);
  add(champ, `${meta ? meta.label || meta.name : cfg.champ} ${"★".repeat(cfg.level)}`);

  const items = cfg.items.filter((cls) => cls && cls !== "NoItem");
  if (items.length) {
    const group = add(Object.assign(document.createElement("span"), { className: "ps-group" }));
    for (const cls of items) {
      const name = state.catalog.sidebarItems.find((i) => i.cls === cls)?.name || cls;
      const src = state.icons.get(cls);
      const node = src ? itemIcon(src, cls, "ps-item") : Object.assign(document.createElement("span"), { className: "ps-chip", textContent: name });
      node.title = name;
      group.appendChild(node);
    }
  }

  const buffs = cfg.buffs.filter(([cls, level, params]) => level > 0 && !idleTeamFlags(cfg, cls, params));
  if (buffs.length) {
    const group = add(Object.assign(document.createElement("span"), { className: "ps-group" }));
    for (const [cls, level] of buffs) {
      const b = state.buffMeta.get(cls);
      const name = b ? b.name : cls;
      const node = document.createElement("span");
      node.className = "ps-buff";
      node.title = b && b.kind === "Trait" ? `${name} ${level}` : name;
      const badge = b && b.kind === "Trait" ? traitBadge(cls, level) : null;
      const src = state.icons.get(cls);
      if (badge) node.appendChild(badge);
      else if (src) node.appendChild(img(src, "ps-item"));
      else node.appendChild(Object.assign(document.createElement("span"), { className: "ps-chip", textContent: name }));
      // a trait's level beside its badge; an augment (one level) needs none
      if (b && b.kind === "Trait") {
        node.appendChild(Object.assign(document.createElement("span"), { className: "ps-level", textContent: level }));
      }
      group.appendChild(node);
    }
  }

  const bonuses = Object.entries(cfg.bonus || {}).filter(([, v]) => Number(v));
  if (bonuses.length) {
    const group = add(Object.assign(document.createElement("span"), { className: "ps-group" }));
    for (const [key, v] of bonuses) {
      // "+30" and the stat's own glyph (icons/stats, the game's rich-text icons), as an item card writes "15%[AD]"
      const how = BONUS_GLYPHS[key];
      const chip = document.createElement("span");
      chip.className = "ps-chip ps-bonus";
      const text = BONUS_SUMMARY[key] ? BONUS_SUMMARY[key](v) : `+${v} ${key}`;
      chip.title = text;
      if (how && state.statIcons.has(how.glyph)) {
        chip.appendChild(document.createTextNode(`+${v}${how.pct ? "%" : ""}`));
        const glyph = document.createElement("img");
        glyph.src = `icons/stats/${how.glyph}.png`;
        glyph.alt = how.name;
        chip.appendChild(glyph);
      } else {
        chip.textContent = text;
      }
      group.appendChild(chip);
    }
  }
}

function renderPlot() {
  renderPlotSummary();
  const entries = selectedRows();
  const hasRows = entries.length > 0;
  $("plotHint").hidden = hasRows;
  $("chartWrap").hidden = !hasRows;
  if (!window.Plotly) return;
  if (!hasRows) {
    Plotly.purge($("chart"));
    renderChartLegend();
    placePlayhead();
    return;
  }

  const payload = state.current;
  const traces = [];
  entries.forEach(({ row, slot }) => {
    const tl = payload.timelines[String(row.idx)];
    const label = row.extra;
    // The slot, not the loop index: the line keeps the colour its table row
    // is wearing however the table is sorted.
    const color = seriesColor(slot);
    traces.push({
      x: tl.t,
      y: tl.cum,
      mode: "lines",
      line: { width: 2.5, color, shape: "linear" },
      name: label,
      hoverinfo: "skip",
    });
  });

  // No title: the section heading already names the chart.
  const layout = {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: { size: 12, color: FONT_COLOR },
    xaxis: {
      title: { text: "Time (s)", font: { color: FONT_COLOR } },
      rangemode: "tozero", // the fight starts at 0 s, though the first damage lands later
      showgrid: true,
      gridcolor: GRID_COLOR,
      zeroline: false,
      tickfont: { color: FONT_COLOR },
    },
    yaxis: {
      title: { text: "Damage", font: { color: FONT_COLOR }, standoff: 10 },
      automargin: true,
      showgrid: true,
      gridcolor: GRID_COLOR,
      zeroline: false,
      tickformat: ",",
      tickfont: { color: FONT_COLOR },
    },
    showlegend: false, // drawn by renderChartLegend, with each row's art
    // no Plotly hover: the pointer moves the playhead's line and card instead (placePlayhead)
    hovermode: false,
    margin: { l: 58, r: 14, t: 12, b: 40 },
  };
  const gd = $("chart");
  Plotly.react(gd, traces, layout, { displaylogo: false, responsive: true }).then(() => {
    // the axes move on every redraw (new rows, a resize): keep the line on its time
    if (!gd.dataset.playheadHooked) {
      gd.dataset.playheadHooked = "1";
      gd.on("plotly_afterplot", () => {
        renderChartLegend();
        placePlayhead();
      });
    }
    renderChartLegend();
    placePlayhead();
  });
}

// The chart's legend: each plotted row's colour, art (an item's icon, framed for artifacts and radiants; a trait's
// badge) and name, at the plot's top-left. Clicking an entry shows its fight in the viewer.
function renderChartLegend() {
  const box = $("chartLegend");
  const gd = $("chart");
  const xa = gd._fullLayout && gd._fullLayout.xaxis;
  const ya = gd._fullLayout && gd._fullLayout.yaxis;
  const entries = !gd.data || $("chartWrap").hidden ? [] : selectedRows();
  box.innerHTML = "";
  box.hidden = !entries.length || !xa;
  if (box.hidden) return;
  const viewed = vizRow();
  for (const { row, slot } of entries) {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "legend-row";
    if (row === viewed) item.classList.add("viewing");
    item.title = "Show this fight in the viewer";
    const swatch = document.createElement("i");
    swatch.style.background = seriesColor(slot);
    item.appendChild(swatch);
    const art = rowArt(row, "legend-art");
    if (art) item.appendChild(art);
    item.appendChild(Object.assign(document.createElement("span"), { textContent: row.extra }));
    item.onclick = () => {
      state.vizRow = { slice: state.slice, extra: row.extra };
      renderResults();
    };
    box.appendChild(item);
  }
  box.style.left = xa._offset + 10 + "px";
  box.style.top = ya._offset + 8 + "px";
}

// The playhead on the chart: a vertical line and a card with every plotted row's damage so far (each line's last
// point at or before that time), at the time under the pointer while it is over the plot, else the fight viewer's.
// Plain elements over the plot rather than Plotly shapes, so following playback costs no re-layout.
function placePlayhead() {
  const line = $("playLine");
  const label = $("playLabel");
  const gd = $("chart");
  const xa = gd._fullLayout && gd._fullLayout.xaxis;
  const ya = gd._fullLayout && gd._fullLayout.yaxis;
  const t = state.hoverTime ?? state.playhead;
  const entries = t == null || !gd.data || $("chartWrap").hidden ? [] : selectedRows();
  if (!entries.length || !xa || !ya) {
    line.hidden = true;
    label.hidden = true;
    return;
  }
  const x = xa._offset + xa.l2p(t);
  line.hidden = false;
  line.style.left = x + "px";
  line.style.top = ya._offset + "px";
  line.style.height = ya._length + "px";

  label.innerHTML = "";
  let highest = 0;
  const head = document.createElement("div");
  head.className = "play-time";
  head.textContent = t.toFixed(2) + " s";
  label.appendChild(head);
  for (const { row, slot } of entries) {
    const tl = state.current.timelines[String(row.idx)];
    // the last point at or before t (binary search; the times are sorted)
    let lo = 0;
    let hi = tl.t.length - 1;
    let k = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (tl.t[mid] <= t + 1e-9) {
        k = mid;
        lo = mid + 1;
      } else hi = mid - 1;
    }
    const value = k < 0 ? 0 : tl.cum[k];
    highest = Math.max(highest, value);
    const item = document.createElement("div");
    item.className = "play-row";
    const swatch = document.createElement("i");
    swatch.style.background = seriesColor(slot);
    const name = document.createElement("span");
    name.textContent = row.extra;
    const num = document.createElement("b");
    num.textContent = Math.round(value).toLocaleString();
    item.append(swatch, name, num);
    label.appendChild(item);
  }
  label.hidden = false;
  // Beside the line (flipped to its left near the right edge), in the half of the plot the lines aren't in at
  // that time, and under the legend rather than over it.
  const right = xa._offset + xa._length;
  const width = label.offsetWidth;
  const height = label.offsetHeight;
  const left = x + 8 + width > right ? x - 8 - width : x + 8;
  const linesLow = ya.l2p(highest) > ya._length / 2; // pixels grow downwards
  let top = linesLow ? ya._offset + 6 : ya._offset + ya._length - height - 6;
  const legend = $("chartLegend").hidden ? null : $("chartLegend");
  if (legend && linesLow) {
    const box = legend.getBoundingClientRect();
    const origin = $("chartWrap").getBoundingClientRect();
    const lx = box.left - origin.left;
    const overlaps = left < lx + box.width && left + width > lx;
    if (overlaps) top = Math.max(top, box.bottom - origin.top + 6);
  }
  label.style.top = top + "px";
  label.style.left = left + "px";
}

// Last, once every declaration above exists (init reads them): whatever the worker said before this script ran
// (index.html's head script kept it), in order.
for (const [kind, event] of window.simWorkerEarly || []) {
  if (kind === "message") worker.onmessage(event);
  else worker.onerror(event);
}
window.simWorkerEarly = null;
