// Shared by the home, ask, and country pages: queries, names, colours, the header, and the search boxes.
import { ONT, ID, GRAPH, SITE, PREFIXES, sparql, describeDataset, graphsFor } from "./sparql.js";

export { ONT, ID, GRAPH, SITE };

// ------------------------------------------------------------------ building the page
// h("a.big", {href}, "text", child, ...): null and false children are skipped
export function h(tag, props = {}, ...children) {
  const [name, ...classes] = tag.split(".");
  const el = document.createElement(name);
  if (classes.length) el.className = classes.join(" ");
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "style") for (const [p, x] of Object.entries(v)) el.style.setProperty(p, x);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

export function svg(tag, props = {}, ...children) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props)) if (v !== undefined && v !== null) el.setAttribute(k, v);
  el.append(...children.flat());
  return el;
}

const ICONS = {
  map: "M3 6l7-3 8 3 7-3v19l-7 3-8-3-7 3zM10 3v19M18 6v19",
  list: "M4 7h20M4 14h20M4 21h20",
  tree: "M4 14h6M10 6v16M10 6h6M10 14h6M10 22h6M20 6h4M20 14h4M20 22h4",
  graph: "M7 8l14 4M7 8l5 13M21 12l-9 9M4 8a3 3 0 1 0 6 0a3 3 0 1 0-6 0M18 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0M9 21a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
};
// every answer is one of four kinds, and each kind has its own colour (--list, --map, ... in site.css)
export const KIND_NAMES = { map: "map", list: "list", tree: "condition tree", graph: "graph" };
export const icon = (kind) => svg("svg", { class: "icon", viewBox: "0 0 28 28", "aria-hidden": "true" }, svg("path", { d: ICONS[kind] }));

// ------------------------------------------------------------------ queries
let connection = null;

// Which endpoint to use (config.json, or ?endpoint=...) and what's in it
export function connect() {
  connection ||= (async () => {
    const r = await fetch(`${SITE}config.json`, { cache: "no-store" });
    const config = r.ok ? await r.json() : {};
    const endpoint = new URL(new URLSearchParams(location.search).get("endpoint") || config.endpoint || "sparql/query", SITE).href;
    const layout = config.layout ? new URL(config.layout, SITE).href : null;
    return { endpoint, layout, ...(await describeDataset(endpoint)) };
  })();
  return connection;
}

const answers = new Map(); // the same question is only sent once per page view

// Rows as plain objects of strings. The query sees every graph but the states on other dates, or only the graphs
// named in `only`, which is much quicker for big lists.
export function ask(text, date, only) {
  const key = `${date}\n${only}\n${text}`;
  if (!answers.has(key)) {
    const p = connect().then(async (c) => {
      const rows = await sparql(c.endpoint, PREFIXES + text, only ? only.map((g) => GRAPH + g) : graphsFor(c.graphs, date || c.defaultDate), c.graphs);
      return rows.map((r) => Object.fromEntries([...r].map(([k, t]) => [k, /name$|^text$/i.test(k) ? tidy(t.value) : t.value])));
    });
    p.catch(() => answers.delete(key));
    answers.set(key, p);
  }
  return answers.get(key);
}

// ------------------------------------------------------------------ names and numbers
// Names and descriptions have blanks the game fills in, like [Root.Capital.GetCapitalName]. Say what goes in each.
const BLANKS = [[/Dynasty/, "the dynasty"], [/Capital/, "the capital"], [/Herself|Himself/i, "themselves"], [/HerHis/, "their"], [/HerHim/, "them"], [/SheHe/, "they"], [/Monarch|Ruler/, "the ruler"], [/Heir/, "the heir"], [/Consort/, "the consort"],
  [/Religion/, "the religion"], [/Culture/, "the culture"], [/Government/, "the government"], [/Nobility|Nobles/, "the nobility"], [/Burghers/, "the burghers"], [/Church|Clergy/, "the clergy"], [/Advisor/, "the advisor"], [/Year/, "the year"],
  [/Area/, "the area"], [/Adjective/, "…"], [/province/i, "the province"], [/Get(Usable|Country)?Name/, "the country"]];
export const tidy = (s) => (!/[[§]/.test(s) ? s : s.replace(/§./g, "").replace(/\[[^\]]*\]/g, (m, at) => {
  const words = (BLANKS.find(([re]) => re.test(m)) || [0, "…"])[1];
  return at === 0 || /[.!?]\s*$/.test(s.slice(0, at)) ? sentence(words) : words;
}).replace(/\bthe the\b/gi, "the"));
export const pathOf = (iri) => iri.replace(ID, "");
export const sentence = (s) => s.charAt(0).toUpperCase() + s.slice(1);
export const humanise = (key) => sentence(key.replace(/_/g, " ").toLowerCase());
export const count = (n, one, many = `${one}s`) => `${Number(n).toLocaleString("en-GB")} ${Number(n) === 1 ? one : many}`;
export const byName = (a, b) => a.name.localeCompare(b.name, "en");
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const niceDate = (iso) => {
  const [y, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
};
// a modifier's or value's name in the middle of a sentence: lower case, except for proper nouns and abbreviations
const PROPER = /^(Holy|Roman|Empire|Hre|Papal|Curia|Hindu|Muslim|Christian|Catholic|Protestant|Buddhist|Confucian|Russian|Ottoman|Persian|Prussian|Egyptian|Arabic|Hessian|Janissar\w+|Jain\w*|Brahmin\w*|Vaisya\w*|Rajput\w*|Maratha\w*|Qizilbash|Dhimmi|Cossack\w*|Sejm|Streltsy|Mamluk\w*)$/;
export const inline = (name) => name.replace(/[\p{Lu}][\p{Ll}]+/gu, (w) => (PROPER.test(w) ? w : w.toLowerCase()));

// The game stores +5% as 0.05. Which modifiers are percentages comes from the wiki's list where it says so;
// these are the exceptions: percentages the wiki calls additive, or doesn't list.
const PERCENT = new Set(["admiral_skill_gain_modifier", "general_skill_gain_modifier", "army_tradition_decay", "navy_tradition_decay",
  "prestige_decay", "capture_ship_chance", "colonist_placement_chance", "local_colonist_placement_chance", "global_missionary_strength",
  "global_heathen_missionary_strength", "global_heretic_missionary_strength", "local_missionary_strength", "global_supply_limit_modifier",
  "local_missionary_maintenance_cost", "min_autonomy_in_territories", "religious_unity"]);
const isPercent = (key, effectType) => effectType === "multiplicative" || PERCENT.has(key)
  || (!effectType && /(influence|loyalty|gain|cost|size)_modifier(_|$)|_influence$/.test(key) && !/amount_check/.test(key));

export function effect(value, key, effectType) {
  if (value === "true") return "Yes";
  if (value === "false") return "No";
  const v = Number(value);
  if (!Number.isFinite(v)) return value;
  const pct = isPercent(key, effectType);
  const n = Math.abs(Math.round(v * (pct ? 100 : 1) * 1000) / 1000);
  return `${v < 0 ? "−" : "+"}${n.toLocaleString("en-GB", { maximumFractionDigits: 3 })}${pct ? "%" : ""}`;
}

const PAGES = new Set(["country", "province", "religion", "idea", "idea_group"]);

// The best page for a thing: its own page, the question it answers, or the graph explorer
export function hrefFor(iri) {
  const path = pathOf(iri);
  const [kind] = path.split("/");
  const rest = encodeURIComponent(path.slice(kind.length + 1));
  // parts of things (country/FRA/ruler/1422-10-22) have no page of their own
  if (path.split("/").length > 2) return `/explore?show=${encodeURIComponent(path)}`;
  if (PAGES.has(kind)) return `/id/${kind}/${rest}`;
  if (kind === "modifier") return `/ask?q=grants&modifier=${rest}`;
  if (kind === "event") return `/ask?q=triggers&event=${rest}`;
  if (kind === "value") return `/ask?q=value&value=${rest}`;
  if (kind === "trade_node") return `/ask?q=trade&node=${rest}`;
  return `/explore?show=${encodeURIComponent(path)}`;
}

// ------------------------------------------------------------------ colours
// The game's country colours, toned down: same hue, less saturated, and nearer to a middle lightness (in OKLab).
const lin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const gam = (c) => Math.round(255 * Math.min(1, Math.max(0, c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055)));
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
const toHex = (cs) => `#${cs.map((c) => c.toString(16).padStart(2, "0")).join("")}`;
const muted = new Map();

export function mute(hex) {
  if (!/^#[0-9a-f]{6}$/i.test(hex || "")) return "#8a9499";
  if (!muted.has(hex)) {
    const [r, g, b] = rgb(hex).map(lin);
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    let L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s;
    let A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
    let B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
    const chroma = Math.hypot(A, B);
    const k = chroma > 0 ? Math.min(0.62, 0.115 / chroma) : 1;
    L = 0.6 + (L - 0.6) * 0.72;
    A *= k;
    B *= k;
    const l2 = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3;
    const m2 = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3;
    const s2 = (L - 0.0894841775 * A - 1.291485548 * B) ** 3;
    muted.set(hex, toHex([
      gam(4.0767416621 * l2 - 3.3077115913 * m2 + 0.2309699292 * s2),
      gam(-1.2684380046 * l2 + 2.6097574011 * m2 - 0.3413193965 * s2),
      gam(-0.0041960863 * l2 - 0.7034186147 * m2 + 1.707614701 * s2)]));
  }
  return muted.get(hex);
}

export const mix = (a, b, t) => {
  const [x, y] = [rgb(a), rgb(b)];
  return toHex(x.map((c, i) => Math.round(255 * (c * (1 - t) + y[i] * t))));
};

// white or near-black, whichever reads better on a background
export function textOn(hex) {
  const [r, g, b] = rgb(hex).map(lin);
  const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return 1.05 / (lum + 0.05) >= (lum + 0.05) / 0.0595 ? "#ffffff" : "#101c24";
}

// ------------------------------------------------------------------ a text box with a list of matches under it
let boxes = 0;

// options: find(text) -> [{name, note, ...}] or a promise of one; pick(option); empty: what to say when nothing matches
export function searchList(input, { find, pick, empty = "Nothing matches" }) {
  const id = `matches-${++boxes}`;
  const list = h("ul.matches", { id, role: "listbox", hidden: true });
  let options = [];
  let active = -1;
  let asked = 0;
  for (const [k, v] of Object.entries({ role: "combobox", "aria-autocomplete": "list", "aria-expanded": "false", "aria-controls": id, autocomplete: "off", spellcheck: "false" })) input.setAttribute(k, v);

  const show = (open) => {
    list.hidden = !open;
    input.setAttribute("aria-expanded", String(open));
    if (!open) input.removeAttribute("aria-activedescendant");
  };
  const mark = (i) => {
    list.children[active]?.setAttribute("aria-selected", "false");
    active = i;
    const el = list.children[i];
    if (!el) return;
    el.setAttribute("aria-selected", "true");
    el.scrollIntoView({ block: "nearest" });
    input.setAttribute("aria-activedescendant", el.id);
  };
  const choose = (o) => {
    show(false);
    pick(o);
  };
  const message = (text) => {
    options = [];
    active = -1;
    list.replaceChildren(h("li.none", { role: "presentation" }, text));
    show(true);
  };
  const update = async () => {
    const turn = ++asked;
    const late = setTimeout(() => turn === asked && message("Loading…"), 150);
    let found;
    try {
      found = await find(input.value.trim());
    } catch (e) {
      console.error(e);
      if (turn === asked) message("The list couldn't be loaded. Try again in a moment.");
      return;
    } finally {
      clearTimeout(late);
    }
    if (turn !== asked) return;
    if (!found) return show(false);
    if (!found.length) return message(empty);
    options = found;
    active = -1;
    list.replaceChildren(...found.map((o, i) => h("li", {
      id: `${id}-${i}`, role: "option", "aria-selected": "false",
      onpointerdown: (e) => e.preventDefault(), // keep the focus in the box
      onclick: () => choose(o),
    }, h("span", {}, o.name), o.note && h("small", {}, o.note))));
    list.scrollTop = 0;
    show(true);
    if (input.value.trim()) mark(0);
  };
  input.addEventListener("input", update);
  input.addEventListener("focus", update);
  input.addEventListener("blur", () => {
    asked++;
    show(false);
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (list.hidden) update();
      else if (options.length) mark((active + (e.key === "ArrowDown" ? 1 : -1) + options.length) % options.length);
    } else if (e.key === "Enter" && !list.hidden && options[active]) {
      e.preventDefault();
      choose(options[active]);
    } else if (e.key === "Escape" && !list.hidden) {
      e.stopPropagation();
      show(false);
    }
  });
  return list;
}

const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
// best matches first: names that start with the text, then a word that does, then anything containing it
export function matching(options, text, limit = 60) {
  const t = fold(text);
  if (!t) return options.slice(0, limit);
  const hits = [];
  for (const o of options) {
    o.hay ??= fold(`${o.name} ${o.also ?? ""}`);
    const at = o.hay.indexOf(t);
    if (at < 0) continue;
    const exact = o.hay.startsWith(`${t} `) || o.hay === t;
    hits.push([exact ? 0 : at === 0 ? 1 : o.hay.includes(` ${t}`) ? 2 : 3, o.rank ?? 0, o.name.length, o]);
  }
  return hits.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]).slice(0, limit).map((x) => x[3]);
}

// A word in a question that opens a searchable list: a button showing the current choice, and a panel with a text box
export function picker({ label, value, options, pick, className = "" }) {
  const wrap = h("span.picker", {});
  const text = h("span", {}, value);
  const button = h("button", { type: "button", "aria-haspopup": "dialog", "aria-expanded": "false", "aria-label": `${label}: ${value}. Change`, class: className }, text, chevron());
  const input = h("input", { type: "search", placeholder: `Find ${/^[aeiou]/i.test(label) ? "an" : "a"} ${label.toLowerCase()}`, "aria-label": `Find ${label.toLowerCase()}` });
  let all = null;
  const list = searchList(input, {
    find: async (t) => matching(await (all ||= Promise.resolve(options()).catch((e) => { all = null; throw e; })), t),
    pick: (o) => {
      close(true);
      pick(o);
    },
  });
  const panel = h("div.panel", { role: "dialog", "aria-label": `Choose ${label.toLowerCase()}`, hidden: true }, input, list);
  const outside = (e) => wrap.contains(e.target) || close();
  function close(refocus) {
    panel.hidden = true;
    button.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", outside);
    if (refocus) button.focus();
  }
  button.addEventListener("click", () => {
    if (!panel.hidden) return close();
    panel.hidden = false;
    // keep the panel on the screen: it hangs from the button's left edge unless there's no room
    panel.style.left = "0px";
    const { right } = panel.getBoundingClientRect();
    const room = document.documentElement.clientWidth - 12;
    if (right > room) panel.style.left = `${room - right}px`;
    button.setAttribute("aria-expanded", "true");
    input.value = "";
    input.focus();
    document.addEventListener("pointerdown", outside);
  });
  panel.addEventListener("keydown", (e) => e.key === "Escape" && close(true));
  panel.addEventListener("focusout", (e) => e.relatedTarget && !wrap.contains(e.relatedTarget) && close());
  wrap.append(button, panel);
  return wrap;
}

export function dropdown({ label, value, options, pick, className = "" }) {
  const select = h("select", { "aria-label": label, class: className }, options.map(([v, name]) => h("option", { value: v }, name)));
  select.value = value;
  select.addEventListener("change", () => pick(select.value));
  return h("span.picker", {}, select, chevron());
}

const chevron = () => svg("svg", { class: "chevron", viewBox: "0 0 18 12", "aria-hidden": "true" }, svg("path", { d: "M2 2l7 7 7-7" }));

// ------------------------------------------------------------------ searching everything
const TYPE_NAMES = { ModifierKey: "Modifier", DerivedValue: "Worked-out value", CasusBelli: "Casus belli", ModifierSource: "Other" };
export const typeName = (t) => TYPE_NAMES[t] || humanise(t.replace(/(?<!^)([A-Z])/g, "_$1"));
const RANK = ["Country", "ModifierKey", "DerivedValue", "Province", "IdeaGroup", "Event", "Area", "Region", "TradeNode", "Religion", "Culture"];
let everything = null;

function loadEverything() {
  everything ||= (async () => {
    const r = await fetch(`${SITE}data/search.json`);
    if (!r.ok) throw new Error(`data/search.json: HTTP ${r.status}`);
    const j = await r.json();
    return j.items.map(([path, name, t]) => {
      const rank = RANK.indexOf(j.types[t]);
      return { iri: j.base + path, name: tidy(name), note: typeName(j.types[t]), also: path.slice(path.indexOf("/") + 1).replace(/_/g, " "), rank: rank < 0 ? RANK.length : rank };
    });
  })();
  everything.catch(() => { everything = null; });
  return everything;
}

export function siteSearch(input) {
  const go = (o) => location.assign(hrefFor(o.iri));
  input.addEventListener("focus", () => loadEverything().catch(() => {}), { once: true });
  const list = searchList(input, {
    find: async (t) => (t.length < 2 ? null : matching(await loadEverything(), t, 40)),
    pick: go,
  });
  const submit = async () => {
    const t = input.value.trim();
    if (t.length < 2) return input.focus();
    const [first] = matching(await loadEverything(), t, 1);
    if (first) go(first);
    else input.focus();
  };
  return { list, submit };
}

// ------------------------------------------------------------------ header, footer, errors
const NAV = [["ask", "/ask", "Ask"], ["countries", "/countries", "Countries"], ["religions", "/religions", "Religions"], ["ideas", "/ideas", "Ideas"], ["explore", "/explore", "Graph explorer"], ["sparql", "/explore?sparql", "Write SPARQL"]];

export function siteHeader(current, { search = true } = {}) {
  const header = document.querySelector("body > header");
  header.append(
    h("a.brand", { href: "/" }, "EU4 graph"),
    h("nav", { "aria-label": "Sections" }, NAV.map(([id, href, name]) => h("a", { href, "aria-current": id === current ? "page" : null }, name))));
  if (search) {
    const input = h("input", { type: "search", "aria-label": "Search everything", placeholder: "Search countries, events, ideas…" });
    const { list } = siteSearch(input);
    header.append(h("div.search", {}, input, list));
  }
}

// shown at the foot of every page; change it in the commit that gets the new tag
const SITE_VERSION = "1.0.0";

export async function siteFooter() {
  const footer = document.querySelector("body > footer");
  const version = h("span", {});
  footer.append(version,
    h("a", { href: `https://github.com/KavanPrice/eu4-graph/releases/tag/v${SITE_VERSION}` }, `Site v${SITE_VERSION}`),
    h("span", {}, "Unofficial fan project, not affiliated with Paradox Interactive"),
    h("span", {}, "Modifier descriptions and formulas from the ", h("a", { href: "https://eu4.paradoxwikis.com/" }, "EU4 wiki"), ", CC BY-SA"),
    h("a", { href: "https://github.com/KavanPrice/eu4-graph" }, "Source code"));
  const c = await connect();
  version.textContent = `EU4 ${(c.version || "").replace(/^v/, "").replace(/\.0$/, "")}${c.built ? `, data built ${niceDate(c.built)}` : ""}`;
}

export const problem = (e) => {
  console.error(e);
  const busy = /answered 429/.test(e.message);
  return h("p.problem", { role: "alert" }, busy ? "Too many questions at once. Wait a few seconds and try again."
    : "The data couldn't be loaded. The server may be waking up, so try again in a few seconds.");
};

// the query behind an answer, and a link that opens it in the explorer
export const queryLink = (query) => `/explore?query=${encodeURIComponent(query)}`;
export function dataPanel(getQuery) {
  const pre = h("pre", { tabindex: "0" });
  const link = h("a", {}, "Run this query in the explorer");
  const panel = h("div.data", { hidden: true }, pre, link);
  const button = h("button.outline", { type: "button", "aria-expanded": "false" }, "Show as data");
  button.addEventListener("click", () => {
    const query = getQuery();
    panel.hidden = !panel.hidden;
    pre.textContent = query;
    link.href = queryLink(query);
    button.textContent = panel.hidden ? "Show as data" : "Hide data";
    button.setAttribute("aria-expanded", String(!panel.hidden));
  });
  return { button, panel };
}
