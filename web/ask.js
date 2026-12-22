// The ask page: a question with words to change, and an answer as a list, a map, a condition tree, or a graph.
// The address holds the whole question, so any answer can be bookmarked or shared.
import { ID, ask, connect, h, svg, icon, KIND_NAMES, picker, dropdown, effect, humanise, inline, count, niceDate, byName, mute, textOn, hrefFor, pathOf,
  typeName, siteHeader, siteFooter, problem, dataPanel } from "./site.js";
import { drawMap, loadWorld } from "./map.js";
import { countriesOn, countryFacts, countryIri, datesOf, landText, nationalIdeas, ideasQuery, relations } from "./countries.js";
import { conditionQuery, conditionTrees, countryNamed, renderCondition } from "./conditions.js";

const $ = (id) => document.getElementById(id);
const code = (text) => h("span.code", {}, text);
const link = (iri, name) => h("a", { href: hrefFor(iri) }, name);
let dates = [];

// ------------------------------------------------------------------ what each word can be
const label = async (iri) => (await ask(`SELECT ?name WHERE { <${iri}> rdfs:label ?name } LIMIT 1`))[0]?.name || pathOf(iri).split("/").pop();
const modifiers = async () => (await ask(`SELECT ?m ?name ?key ?n WHERE {
  { SELECT ?m (COUNT(?g) AS ?n) WHERE { ?g ont:modifier ?m } GROUP BY ?m } ?m rdfs:label ?name ; ont:key ?key }`, null, ["modifiers"]))
  .map((r) => ({ name: r.name, note: count(r.n, "source"), also: r.key.replace(/_/g, " "), value: r.key, rank: -Math.log10(Number(r.n)) })).sort(byName);
const events = (where) => async () => (await ask(`SELECT DISTINCT ?e ?name ?key WHERE { ?e a ont:Event ; rdfs:label ?name ; ont:key ?key . ${where} }`, null, ["scripted-grants"]))
  .map((r) => ({ name: r.name, note: r.key, also: r.key, value: r.key })).sort(byName);
const values = async () => (await ask("SELECT ?v ?name ?key WHERE { ?v a ont:DerivedValue ; rdfs:label ?name ; ont:key ?key }")).map((r) => ({ name: r.name, value: r.key })).sort(byName);
const nodes = async () => (await ask("SELECT ?n ?name WHERE { ?n a ont:TradeNode ; rdfs:label ?name }")).map((r) => ({ name: r.name, value: r.n.split("/").pop() })).sort(byName);

const WORDS = {
  modifier: { label: "Modifier", iri: (v) => `${ID}modifier/${v}`, options: () => modifiers },
  country: { label: "Country", iri: (v) => countryIri(v), options: (s, dated) => () => (dated ? countriesOn(s.date) : allCountries()) },
  event: { label: "Event", iri: (v) => `${ID}event/${v}`, options: () => events("") },
  start: { label: "Event", iri: (v) => `${ID}event/${v}`, options: () => events("?option ont:partOf ?e ; ont:triggersEvent ?next") },
  value: { label: "Value", iri: (v) => `${ID}value/${v}`, options: () => values },
  node: { label: "Trade node", iri: (v) => `${ID}trade_node/${v}`, options: () => nodes },
};
const allCountries = async () => (await ask("SELECT ?c ?name WHERE { ?c a ont:Country ; rdfs:label ?name }"))
  .map((r) => ({ name: r.name, note: r.c.split("/").pop(), also: r.c.split("/").pop(), value: r.c.split("/").pop() })).sort(byName);
const THINGS = [["Event", "events"], ["Decision", "decisions"], ["Mission", "missions"], ["GovernmentReform", "government reforms"], ["MissionSeries", "mission trees"], ["Disaster", "disasters"]];

// ------------------------------------------------------------------ the questions
// words: text, or {word} for a picker. answer(state) -> {title, body: [elements], about, query, explore}
const QUESTIONS = {
  grants: { kind: "list", name: "What grants a modifier?", start: { modifier: "discipline" }, words: ["What grants", { word: "modifier" }, "?"], answer: grants },
  borders: { kind: "map", name: "Who borders a country?", start: { country: "FRA", date: null }, words: ["Who borders", { word: "country", dated: true }, "on", { word: "date" }, "?"], answer: borders },
  triggers: { kind: "tree", name: "What triggers an event?", start: { event: "flavor_fra.3122" }, words: ["What triggers", { word: "event" }, "?"], answer: triggers },
  value: { kind: "graph", name: "How is a value worked out?", start: { value: "maximum_manpower" }, words: ["How is", { word: "value" }, "worked out?"], answer: workedOut },
  mentions: { kind: "list", name: "What mentions a country?", start: { thing: "Event", country: "FRA" }, words: ["Which", { word: "thing" }, "mention", { word: "country" }, "?"], answer: mentions },
  ideas: { kind: "list", name: "What do national ideas add up to?", start: { country: "FRA" }, words: ["What do the ideas of", { word: "country" }, "add up to?"], answer: ideas },
  friends: { kind: "map", name: "Who is on a country's side?", start: { country: "FRA", date: null }, words: ["Who are the allies and subjects of", { word: "country", dated: true }, "on", { word: "date" }, "?"], answer: friends },
  leads: { kind: "graph", name: "What does an event lead to?", start: { start: "incidents_bur_inheritance.1" }, words: ["What does", { word: "start" }, "lead to?"], answer: leads },
  trade: { kind: "graph", name: "Where does trade flow?", start: { node: "constantinople" }, words: ["Where does trade flow from", { word: "node" }, "?"], answer: trade },
};

// ------------------------------------------------------------------ answers: lists
const table = (heads, rows) => h("div.scroll", {}, h("table", {}, h("thead", {}, h("tr", {}, heads.map(([name, cls]) => h("th", { scope: "col", class: cls }, name)))), h("tbody", {}, rows)));

// a long list, a few rows at a time, with buttons for its kinds
function longList({ rows, kinds = [], heads, row, noun, step = 12 }) {
  let chosen = "";
  let shown = step;
  const filters = h("div.filters", { role: "group", "aria-label": "Show only one kind" });
  const holder = h("div", {});
  const status = h("span", { "aria-live": "polite" });
  const more = h("button.solid", { type: "button" }, `Show ${step * 4} more`);
  more.addEventListener("click", () => {
    shown += step * 4;
    draw();
  });
  const draw = () => {
    const matching = rows.filter((r) => !chosen || r.kind === chosen);
    holder.replaceChildren(table(heads, matching.slice(0, shown).map(row)));
    status.textContent = `Showing ${Math.min(shown, matching.length)} of ${count(matching.length, noun)}`;
    more.hidden = matching.length <= shown;
    for (const b of filters.children) if (b.dataset) b.setAttribute("aria-pressed", String(b.dataset.kind === chosen));
  };
  if (kinds.length > 1) {
    const choose = (k) => () => {
      chosen = k;
      shown = step;
      draw();
    };
    const button = (k, name, n) => h("button", { type: "button", "data-kind": k, onclick: choose(k) }, `${name} `, h("b", {}, n));
    const rest = kinds.slice(6).map(([k, n]) => button(k, humanise(k), n));
    filters.append(button("", "All", kinds.reduce((s, [, n]) => s + n, 0)), ...kinds.slice(0, 6).map(([k, n]) => button(k, humanise(k), n)));
    if (rest.length) {
      const all = h("button", { type: "button", onclick: () => all.replaceWith(...rest) }, `${rest.length} more kinds`);
      if (rest.length < 3) filters.append(...rest);
      else filters.append(all);
    }
  }
  draw();
  return [kinds.length > 1 && filters, holder, h("div.more", {}, more, status)];
}

const tally = (rows, keyOf) => {
  const kinds = new Map();
  for (const r of rows) {
    if (!kinds.has(r.kind)) kinds.set(r.kind, new Set());
    kinds.get(r.kind).add(keyOf(r));
  }
  return [...kinds].map(([k, s]) => [k, s.size]).sort((a, b) => b[1] - a[1]);
};

async function grants({ modifier }) {
  const m = WORDS.modifier.iri(modifier);
  const query = `SELECT DISTINCT ?source ?name ?kind ?group ?value WHERE {
  ?source ont:grants ?g ; ont:sourceKind ?kind ; rdfs:label ?name .
  ?g ont:modifier <${m}> ; ont:value ?value .
  OPTIONAL { ?source ont:partOf ?p . ?p a ont:IdeaGroup ; rdfs:label ?group }
} ORDER BY DESC(?value)`;
  const [found, [info], feeds] = await Promise.all([
    ask(query),
    ask(`SELECT * WHERE { <${m}> rdfs:label ?name ; ont:key ?key OPTIONAL { <${m}> ont:effectType ?effectType } OPTIONAL { <${m}> ont:scope ?scope } OPTIONAL { <${m}> rdfs:comment ?text } } LIMIT 1`),
    ask(`SELECT ?v ?name WHERE { ?v ont:dependsOn <${m}> ; rdfs:label ?name }`),
  ]);
  if (!info) return nothing(`There's no modifier called ${modifier}`);
  // an idea can belong to several countries' ideas: one row, naming them all
  const merged = new Map();
  for (const r of found) {
    const k = `${r.source} ${r.value}`;
    if (!merged.has(k)) merged.set(k, { ...r, groups: [] });
    if (r.group) merged.get(k).groups.push(r.group);
  }
  const rows = [...merged.values()];
  rows.sort((a, b) => Number(b.value) - Number(a.value) || a.name.localeCompare(b.name, "en"));
  const sources = new Set(rows.map((r) => r.source)).size;
  return {
    title: rows.length ? `${count(sources, "thing")} ${sources === 1 ? "changes" : "change"} ${inline(info.name)}` : `Nothing in the game files grants ${inline(info.name)}`,
    body: rows.length ? longList({
      rows, kinds: tally(rows, (r) => r.source), noun: "effect", heads: [["Source", "wide"], ["Kind"], ["Effect", "right"]],
      row: (r) => h("tr", {}, h("th", { scope: "row" }, link(r.source, r.name), r.groups.length > 0 && !r.name.startsWith(r.groups[0]) && h("span", {}, ` from ${r.groups.slice(0, 3).join(", ")}${r.groups.length > 3 ? ` and ${r.groups.length - 3} more` : ""}`)),
        h("td", {}, humanise(r.kind)), h("td.right", { class: Number(r.value) < 0 ? "effect minus" : "effect" }, effect(r.value, info.key, info.effectType))),
    }) : [],
    about: {
      what: "Modifier", name: info.name, text: info.text,
      facts: [["Applies to", info.scope && `A ${info.scope}`], ["Used to work out", feeds.length && h("span.links", {}, feeds.map((f) => link(f.v, f.name)))], ["Name in files", code(info.key)]],
    },
    query, explore: `/explore?run=grants&on=modifier/${modifier}`,
  };
}

async function mentions({ thing, country }) {
  const c = countryIri(country);
  const query = `SELECT DISTINCT ?x ?name ?key ?role WHERE {
  ?condition ont:references <${c}> .
  { ?x ont:condition ?condition } UNION { ?block ont:condition ?condition ; ont:inSource ?x } UNION { ?option ont:condition ?condition ; ont:partOf ?x }
  ?x a ont:${thing} ; rdfs:label ?name ; ont:key ?key .
} ORDER BY ?name`;
  const [rows, name] = await Promise.all([ask(query), label(c)]);
  const plural = Object.fromEntries(THINGS)[thing] || "things";
  const seen = [...new Map(rows.map((r) => [r.x, r])).values()];
  return {
    title: seen.length ? `${count(seen.length, plural.replace(/s$/, ""), plural)} ${seen.length === 1 ? "mentions" : "mention"} ${name}` : `No ${plural} mention ${name}`,
    body: seen.length ? longList({
      rows: seen, noun: plural.replace(/s$/, ""), heads: [["Name", "wide"], ["Name in files"]], step: 15,
      row: (r) => h("tr", {}, h("th", { scope: "row" }, link(r.x, r.name)), h("td.code", {}, r.key)),
    }) : [],
    note: `Counts ${plural} whose conditions name ${name}, not ones that only mention it in their text.`,
    about: await aboutCountry(country), query, explore: `/explore?run=mentions&on=country/${country}`,
  };
}

async function ideas({ country }) {
  const c = countryIri(country);
  const [groups, name, about] = await Promise.all([nationalIdeas(country), label(c), aboutCountry(country)]);
  const query = ideasQuery(`<${c}>`);
  if (!groups.length) return { ...nothing(`${name} has no ideas of its own`), note: "It uses a set shared by its culture or region, or the ordinary national ideas.", about, query };
  const body = groups.flatMap((g) => {
    const totals = new Map();
    for (const idea of g.ideas) {
      for (const e of idea.effects) {
        const t = totals.get(e.modifier) || { ...e, total: 0, from: [] };
        t.total += e.value === "true" ? NaN : Number(e.value);
        t.from.push(idea.name);
        totals.set(e.modifier, t);
      }
    }
    return [groups.length > 1 && h("h3", {}, g.name), table([["Modifier", "wide"], ["From"], ["In total", "right"]], [...totals.values()].map((t) => h("tr", {},
      h("th", { scope: "row" }, link(t.modifier, t.modifierName)), h("td", {}, t.from.join(", ")),
      h("td.right", { class: t.total < 0 ? "effect minus" : "effect" }, Number.isNaN(t.total) ? "Yes" : effect(String(t.total), t.key, t.effectType)))))];
  });
  const n = groups[0].ideas.length - 2;
  return { title: `What ${name}'s ${n > 0 ? `${n} ideas, traditions, and ambition` : "national ideas"} add up to`, body, about, query, explore: `/explore?run=neighbours&on=country/${country}` };
}

// ------------------------------------------------------------------ answers: maps
async function aboutCountry(tag, date) {
  // on the date asked about if it exists then, or else on the first date it does
  const [dated, { defaultDate }] = await Promise.all([datesOf(tag), connect()]);
  const on = [date, defaultDate, dated[0]].find((d) => dated.includes(d)) || defaultDate;
  const f = await countryFacts(tag, on);
  if (!f) return null;
  const known = f.exists;
  return {
    what: known ? `Country on ${niceDate(on)}` : "Country", name: f.name, colour: f.colour, href: `/id/country/${tag}${known ? `?date=${on}` : ""}`, more: `Open the ${f.name} page`,
    text: known ? null : "Not on the map at any of the game's start dates.",
    facts: known ? [["Ruler", f.ruler && `${f.ruler}${f.adm ? ` (${f.adm}/${f.dip}/${f.mil})` : ""}`], ["Government", f.reforms.join(", ") || f.government], ["Capital", f.capital], ["Religion", f.religion], ["Culture", f.culture],
      ["Size", landText(f)]] : [],
  };
}

const chips = (people, note) => h("ul.chips", {}, people.map((x) => h("li", {}, h("a", { href: `/id/country/${x.tag}`, style: { "--c": x.colour } }, x.name, note?.(x) && h("small", {}, note(x))))));

async function onMap(state, choose, say, note) {
  const { country, date } = state;
  const [facts, people, world, about] = await Promise.all([countryFacts(country, date), relations(country, date), loadWorld(date), aboutCountry(country, date)]);
  if (!facts) return nothing(`There's no country with the tag ${country}`);
  if (!facts.exists) {
    const on = await datesOf(country);
    return {
      ...nothing(`${facts.name} doesn't exist on ${niceDate(date)}`), about,
      note: on.length ? h("span", {}, "It's on the map on ", on.flatMap((d, i) => [i ? ", " : "", h("a", { href: address({ ...state, date: d }) }, niceDate(d))]), ".") : "It isn't on the map at any of the game's start dates.",
    };
  }
  const chosen = people.filter(choose);
  return {
    title: say(chosen, facts.name),
    body: [drawMap(world, { label: `Map with ${facts.name} and ${chosen.map((x) => x.name).join(", ") || "no other countries"} picked out`, focus: countryIri(country), near: new Set(chosen.map((x) => x.iri)) }), chosen.length > 0 && chips(chosen, note)],
    about, explore: `/explore?run=neighbours&on=country/${country}&date=${date}`,
  };
}

const tie = (x) => [...x.ties].join(", ");
async function borders(state) {
  const a = await onMap(state, (x) => x.borders, (list, name) => (list.length ? `${count(list.length, "country borders", "countries border")} ${name}` : `No country borders ${name}`), tie);
  return { query: `SELECT ?neighbour ?name WHERE {\n  <${countryIri(state.country)}> ont:bordersCountry ?neighbour .\n  ?neighbour rdfs:label ?name\n}`, ...a };
}
async function friends(state) {
  const a = await onMap(state, (x) => x.ties.size > 0, (list, name) => (list.length ? `${name} has ties to ${count(list.length, "country", "countries")}` : `${name} has no allies, subjects, or overlord`), tie);
  const c = `<${countryIri(state.country)}>`;
  return { query: `SELECT ?tie ?country ?name WHERE {\n  { ${c} ont:alliedWith ?country BIND("ally" AS ?tie) }\n  UNION { ${c} ont:overlordOf ?country BIND("subject" AS ?tie) }\n  UNION { ?country ont:overlordOf ${c} BIND("overlord" AS ?tie) }\n  ?country rdfs:label ?name\n}`, ...a };
}

// ------------------------------------------------------------------ answers: condition trees
async function triggers({ event }) {
  const e = WORDS.event.iri(event);
  const [trees, [info], sources] = await Promise.all([
    conditionTrees(e),
    ask(`SELECT * WHERE { <${e}> rdfs:label ?name ; ont:key ?key OPTIONAL { <${e}> ont:description ?text } OPTIONAL { <${e}> ont:eventScope ?scope } OPTIONAL { <${e}> ont:definedIn ?file } } LIMIT 1`),
    ask(`SELECT DISTINCT ?x ?name ?type ?whole ?wholeName WHERE {
  { SELECT ?x WHERE { ?x ont:triggersEvent <${e}> } } ?x a ?type .
  OPTIONAL { ?x rdfs:label ?name } OPTIONAL { ?x ont:partOf ?whole . ?whole a ont:Event ; rdfs:label ?wholeName } }`),
  ]);
  if (!info) return nothing(`There's no event called ${event}`);
  const from = new Map();
  for (const s of sources) {
    const type = s.type.split("#")[1];
    if (type === "ModifierSource" || type === "ScriptObject") continue;
    from.set(s.whole || s.x, { iri: s.whole || s.x, name: s.wholeName || s.name || pathOf(s.x), note: s.whole ? `Event, option “${s.name}”` : typeName(type) });
  }
  const real = trees.filter((t) => t.children.length || t.type === "TriggerCall");
  const body = [];
  if (real.length) body.push(h("div.condition", {}, real.map((t) => renderCondition(t))));
  if (from.size) {
    const all = [...from.values()].sort(byName);
    body.push(h("h3", {}, real.length ? "These can also set it off" : "These set it off"), h("ul.sources", {}, all.slice(0, 40).map((s) => h("li", {}, link(s.iri, s.name), " ", h("small", {}, s.note)))));
    if (all.length > 40) body.push(h("p.note", {}, `And ${all.length - 40} more.`));
  }
  const place = countryNamed(trees);
  return {
    title: real.length ? "It can happen when…" : from.size ? "It only happens when something sets it off" : "The game files give no conditions for it",
    body,
    about: {
      what: info.scope === "province_event" ? "Event in a province" : "Event", name: info.name, text: info.text && info.text.length > 420 ? `${info.text.slice(0, info.text.lastIndexOf(" ", 400))}…` : info.text,
      facts: [["Happens to", place && link(place.iri, place.name)], ["Leads to", h("a", { href: `/ask?q=leads&start=${encodeURIComponent(event)}` }, "See what follows")], ["Name in files", code(info.key)], ["File", info.file && code(info.file)]],
    },
    query: conditionQuery(e), explore: `/explore?run=conditions&on=event/${encodeURIComponent(event)}`,
  };
}

// ------------------------------------------------------------------ answers: graphs
const BOX = 226;
const lines = (text, width = 25) => {
  const out = [""];
  for (const w of text.split(" ")) {
    if (out[out.length - 1] && (out[out.length - 1] + w).length > width) out.push("");
    out[out.length - 1] += `${out[out.length - 1] ? " " : ""}${w}`;
  }
  return out;
};

// boxes: Map(id -> {name, note, href, filled}); links: [[from, to]]. Laid out left to right by the layout service.
async function drawGraph(boxes, links, title) {
  const list = [...boxes].map(([id, b]) => {
    const text = lines(b.name);
    return { id, ...b, text, w: BOX, h: 22 + text.length * 21 + (b.note ? 19 : 0) };
  });
  let pos = null;
  const { layout } = await connect();
  if (layout) {
    try {
      const r = await fetch(layout, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode: "tree", nodes: list.map(({ id, w, h: hh }) => ({ id, w: w + 30, h: hh + 10 })), edges: links }) });
      if (r.ok) pos = (await r.json()).positions;
    } catch (e) {
      console.warn("layout service unavailable", e);
    }
  }
  if (!pos) {
    // without the service: one column per step from the first box
    const depth = new Map([[list[0].id, 0]]);
    for (const [id, d] of depth) for (const [a, b] of links) if (a === id && !depth.has(b)) depth.set(b, d + 1);
    const rows = [];
    pos = Object.fromEntries(list.map((b) => {
      const d = depth.get(b.id) || 0;
      rows[d] = (rows[d] || 0) + b.h + 14;
      return [b.id, [d * (BOX + 90), rows[d] - b.h / 2]];
    }));
  }
  const x1 = Math.min(...list.map((b) => pos[b.id][0] - b.w / 2)) - 14;
  const x2 = Math.max(...list.map((b) => pos[b.id][0] + b.w / 2)) + 14;
  const y1 = Math.min(...list.map((b) => pos[b.id][1] - b.h / 2)) - 14;
  const y2 = Math.max(...list.map((b) => pos[b.id][1] + b.h / 2)) + 14;
  const size = new Map(list.map((b) => [b.id, b]));
  const pic = svg("svg", { viewBox: `${x1} ${y1} ${x2 - x1} ${y2 - y1}`, role: "group", "aria-label": title, class: "boxes", style: `--w:${Math.round(x2 - x1)}px` });
  for (const [a, b] of links) {
    const [ax, ay] = pos[a];
    const [bx, by] = pos[b];
    const back = bx <= ax;
    const sx = ax + ((back ? -1 : 1) * size.get(a).w) / 2;
    const ex = bx + ((back ? 1 : -1) * size.get(b).w) / 2;
    const bend = (ex - sx) / 2;
    pic.append(svg("path", { d: `M${sx} ${ay}C${sx + bend} ${ay} ${ex - bend} ${by} ${ex} ${by}` }));
  }
  for (const b of list) {
    const [x, y] = pos[b.id];
    const g = svg(b.href ? "a" : "g", { class: b.filled ? "filled" : "plain", href: b.href }, svg("rect", { x: x - b.w / 2, y: y - b.h / 2, width: b.w, height: b.h, rx: 5 }));
    const top = y - b.h / 2 + 11 + 15;
    b.text.forEach((t, i) => {
      const line = svg("text", { x, y: top + i * 21 });
      line.textContent = t;
      g.append(line);
    });
    if (b.note) {
      const line = svg("text", { x, y: top + b.text.length * 21 - 2, class: "small" });
      line.textContent = b.note;
      g.append(line);
    }
    pic.append(g);
  }
  return h("div.scroll", { tabindex: "0", role: "region", "aria-label": `${title}. Scrolls sideways if it's wider than the screen.` }, pic);
}

async function workedOut({ value }) {
  const v = WORDS.value.iri(value);
  const query = `SELECT DISTINCT ?from ?to ?name ?type ?key ?number WHERE {
  <${v}> ont:dependsOn* ?from . ?from ont:dependsOn ?to . ?to rdfs:label ?name .
  OPTIONAL { ?to a ?type } OPTIONAL { ?to ont:key ?key } OPTIONAL { ?to a ont:Define ; ont:value ?number }
}`;
  const [rows, [info]] = await Promise.all([ask(query),
    ask(`SELECT * WHERE { <${v}> rdfs:label ?name ; ont:key ?key OPTIONAL { <${v}> ont:formulaText ?formula } OPTIONAL { <${v}> ont:valueScope ?scope } OPTIONAL { <${v}> ont:source ?source } } LIMIT 1`)]);
  if (!info) return nothing(`There's no value called ${value}`);
  const boxes = new Map([[v, { name: info.name, filled: true }]]);
  for (const r of rows) {
    const define = r.type?.endsWith("#Define");
    const known = r.to.startsWith(ID);
    boxes.set(r.to, {
      name: define ? humanise(r.key) : r.name.charAt(0).toUpperCase() + r.name.slice(1), filled: r.type?.endsWith("#DerivedValue"), href: known ? hrefFor(r.to) : null,
      note: define ? `Fixed number: ${r.number}` : r.type?.endsWith("#ModifierKey") ? r.key : known ? null : "Set on each province",
    });
  }
  const links = [...new Map(rows.map((r) => [`${r.from} ${r.to}`, [r.from, r.to]])).values()];
  return {
    title: `What ${inline(info.name)} depends on`,
    body: [info.formula && h("p.formula", {}, info.formula.charAt(0).toUpperCase() + info.formula.slice(1)), await drawGraph(boxes, links, `What ${inline(info.name)} depends on`)],
    note: "Filled boxes are worked out from the boxes to their right. The small print is each modifier's name in the game files; pick one to see what grants it.",
    about: { what: "Worked-out value", name: info.name, facts: [["Belongs to", info.scope && `A ${info.scope}`], ["Formula from", info.source && h("a", { href: info.source }, "EU4 wiki")], ["Name in files", code(info.key)]] },
    query, explore: `/explore?run=value&on=value/${value}`,
  };
}

async function leads({ start }) {
  const first = WORDS.start.iri(start);
  const boxes = new Map([[first, { name: await label(first), note: start, filled: true, href: hrefFor(first) }]]);
  const links = new Map();
  let edge = [first];
  let cut = false;
  const step = (from) => `SELECT DISTINCT ?from ?to ?name ?key WHERE {
  VALUES ?from { ${from.map((x) => `<${x}>`).join(" ")} }
  { ?option ont:partOf ?from ; ont:triggersEvent ?to } UNION { ?from ont:triggersEvent ?to }
  ?to rdfs:label ?name ; ont:key ?key .
}`;
  // follow the chain a few steps, but stop before it's too big to read
  for (let depth = 0; depth < 5 && edge.length; depth++) {
    const next = [];
    for (const r of await ask(step(edge))) {
      if (!boxes.has(r.to)) {
        if (boxes.size >= 60) {
          cut = true;
          continue;
        }
        boxes.set(r.to, { name: r.name, note: r.key, href: hrefFor(r.to) });
        next.push(r.to);
      }
      if (r.from !== r.to) links.set(`${r.from} ${r.to}`, [r.from, r.to]);
    }
    edge = next;
  }
  const { name } = boxes.get(first);
  const about = (await triggers({ event: start })).about;
  const n = boxes.size - 1;
  return {
    title: n ? `${name} can lead to ${count(n, "more event")}` : `${name} doesn't set off any other event`,
    body: n ? [await drawGraph(boxes, [...links.values()], `Events that follow ${name}`)] : [],
    note: n ? `Each line is an event setting off another, from one of its options or by itself.${cut || edge.length ? " The chain goes on further than this." : ""}` : null,
    about: about && { ...about, facts: about.facts.map((f) => (f[0] === "Leads to" ? ["Conditions", h("a", { href: hrefFor(first) }, "See what triggers it")] : f)) },
    query: step([first]), explore: `/explore?run=chain&on=event/${encodeURIComponent(start)}`,
  };
}

async function trade({ node }) {
  const first = WORDS.node.iri(node);
  const query = `SELECT DISTINCT ?from ?to ?name WHERE {\n  <${first}> ont:flowsTo* ?from . ?from ont:flowsTo ?to . ?to rdfs:label ?name\n}`;
  const [rows, name, into] = await Promise.all([ask(query), label(first), ask(`SELECT ?n ?name WHERE { ?n ont:flowsTo <${first}> ; rdfs:label ?name } ORDER BY ?name`)]);
  const boxes = new Map([[first, { name, filled: true }]]);
  for (const r of rows) boxes.set(r.to, { name: r.name, href: hrefFor(r.to) });
  const out = new Set(rows.map((r) => r.from));
  for (const [id, b] of boxes) if (!out.has(id)) b.note = "Trade stops here";
  return {
    title: rows.length ? `From ${name}, trade can reach ${count(boxes.size - 1, "node")}` : `${name} is an end node: trade stops here`,
    body: rows.length ? [await drawGraph(boxes, rows.map((r) => [r.from, r.to]), `Trade downstream of ${name}`)] : [],
    about: { what: "Trade node", name, facts: [["Trade flows in from", into.length ? h("span.links", {}, into.map((n) => link(n.n, n.name))) : "Nowhere"], ["Name in files", code(node)]] },
    query, explore: "/explore?run=trade",
  };
}

// ------------------------------------------------------------------ the page
const nothing = (title) => ({ title, body: [] });

function read() {
  const p = new URLSearchParams(location.search);
  const id = QUESTIONS[p.get("q")] ? p.get("q") : "grants";
  const state = { q: id };
  for (const [k, v] of Object.entries(QUESTIONS[id].start)) state[k] = p.get(k) || v || dates.default;
  if (state.date && !dates.includes(state.date)) state.date = dates.default;
  // values end up inside queries, so only characters that names in the data use are let through
  for (const k of Object.keys(state)) if (!/^[\p{L}\p{N}_.\-]+$/u.test(state[k])) state[k] = QUESTIONS[id].start[k];
  if (state.thing && !THINGS.some(([t]) => t === state.thing)) state.thing = "Event";
  return state;
}

function address(state) {
  const p = new URLSearchParams(state);
  const endpoint = new URLSearchParams(location.search).get("endpoint");
  if (endpoint) p.set("endpoint", endpoint);
  return `/ask?${p}`;
}

function go(state) {
  history.pushState(null, "", address(state));
  show();
}

let turn = 0;
async function show({ first = false } = {}) {
  const mine = ++turn;
  const state = read();
  const question = QUESTIONS[state.q];
  document.body.dataset.kind = question.kind;

  // the sentence
  const parts = await Promise.all(question.words.map(async (w) => {
    if (typeof w === "string") return h("span", { class: w === "?" ? "mark" : null }, w);
    const pick = (o) => go({ ...state, [w.word]: o.value ?? o });
    if (w.word === "date") return dropdown({ label: "Date", value: state.date, options: dates.map((d) => [d, niceDate(d)]), pick });
    if (w.word === "thing") return dropdown({ label: "Kind of thing", value: state.thing, options: THINGS, pick });
    const word = WORDS[w.word];
    const name = await label(word.iri(state[w.word])).catch(() => state[w.word]);
    return picker({ label: word.label, value: ["modifier", "value"].includes(w.word) ? inline(name) : name, options: word.options(state, w.dated), pick });
  }));
  if (mine !== turn) return;
  // a question mark belongs to the word before it
  const sentence = $("sentence");
  sentence.replaceChildren(...parts);
  const text = question.words.map((w, i) => (typeof w === "string" ? w : parts[i].querySelector("select") ? parts[i].querySelector("select").selectedOptions[0].text : parts[i].querySelector("button span").textContent)).join(" ").replace(/ \?/, "?");
  document.title = `${text} EU4 graph`;

  $("questions").replaceChildren(...Object.entries(QUESTIONS).map(([id, q]) => {
    // keep the country, event, or date already chosen
    const kept = Object.fromEntries(Object.keys(q.start).map((k) => [k, state[k] || q.start[k] || dates.default]));
    return h("a", { href: address({ q: id, ...kept }), "data-kind": q.kind, "aria-current": id === state.q ? "true" : null, onclick: (e) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      go({ q: id, ...kept });
      document.querySelector(".question").scrollIntoView({ block: "nearest" });
    } }, icon(q.kind), h("span", {}, h("b", {}, q.name), h("small", {}, `Opens a ${KIND_NAMES[q.kind]}`)));
  }));

  // the answer
  const box = $("answer");
  const waiting = setTimeout(() => mine === turn && box.replaceChildren(h("p.waiting", {}, "Looking it up…")), first ? 0 : 200);
  let a;
  try {
    a = await question.answer(state);
  } catch (e) {
    if (mine === turn) box.replaceChildren(problem(e));
    return;
  } finally {
    clearTimeout(waiting);
  }
  if (mine !== turn) return;
  const data = a.query && dataPanel(() => a.query);
  box.replaceChildren(
    h("div.title", {}, h("h2", {}, a.title), h("span.kind", {}, icon(question.kind), KIND_NAMES[question.kind].replace(/^./, (c) => c.toUpperCase()))),
    ...a.body.filter(Boolean), ...(a.note ? [h("p.note", {}, a.note)] : []),
    ...(data ? [h("div.actions", {}, data.button, a.explore && h("a.outline", { href: a.explore }, "Open in graph explorer")), data.panel] : []));
  about(a.about);
}

function about(x) {
  const box = $("about");
  box.hidden = !x;
  if (!x) return box.replaceChildren();
  const facts = x.facts.filter(([, v]) => v);
  box.replaceChildren(
    h("div.head", { style: x.colour ? { background: x.colour, color: textOn(x.colour) } : {} }, h("p", {}, x.what), h("h2", {}, x.name)),
    ...(x.text ? [h("p", {}, x.text)] : []),
    ...(facts.length ? [h("dl", {}, facts.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]))] : []),
    ...(x.href ? [h("a.gold", { href: x.href }, x.more)] : []));
}

siteHeader("ask");
siteFooter().catch(() => {});
try {
  const c = await connect();
  dates = c.dates;
  dates.default = c.defaultDate;
  window.addEventListener("popstate", () => show());
  await show({ first: true });
} catch (e) {
  $("answer").replaceChildren(problem(e));
}
