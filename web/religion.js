// A religion's page: https://eu4graph.dev/id/religion/catholic
import { ask, connect, h, hrefFor, mute, niceDate, textOn, count, humanise } from "./site.js";
import { drawMap, loadFaiths } from "./map.js";
import { chip, chosenDate, dataFoot, dateButtons, effectWords, mentions, shortList, start, subject } from "./pages.js";

const me = subject();

const spreadQuery = () => `SELECT ?graph (COUNT(?p) AS ?provinces) (SUM(?tax + ?production + ?manpower) AS ?development) WHERE {
  GRAPH ?graph { ?p ont:religion <${me.iri}> ; ont:baseTax ?tax ; ont:baseProduction ?production ; ont:baseManpower ?manpower }
} GROUP BY ?graph`;
const followersQuery = () => `SELECT ?graph (COUNT(?c) AS ?countries) WHERE { GRAPH ?graph { ?c ont:religion <${me.iri}> ; ont:existsAtSnapshot true } } GROUP BY ?graph`;

function top(f, date, dates, now, map) {
  const sum = (n, one, many) => h("div", {}, h("b", {}, Number(n || 0).toLocaleString("en-GB")), Number(n) === 1 ? one : many);
  return h("section.country", { "aria-label": f.name, style: { "--c": f.colour, "--on": textOn(f.colour) } },
    h("div.facts", {},
      h("div", {}, h("h1", { class: f.name.length > 10 ? "long" : null }, f.name), h("p.under", {}, f.group === f.name ? "Religion" : `${f.group} religion`)),
      h("div.sums", {}, sum(now.provinces, "province", "provinces"), sum(now.development, "development", "development"), sum(now.countries, "country", "countries")),
      dateButtons(`Show ${f.name} on`, dates, date)),
    map);
}

// ------------------------------------------------------------------ what it grants
const BLOCKS = { country: "If it's your state religion", country_as_secondary: "If it's your secondary religion", province: "In every province that follows it" };
function grants(rows) {
  const blocks = new Map();
  for (const r of rows) {
    if (!blocks.has(r.path)) blocks.set(r.path, []);
    if (!blocks.get(r.path).some((e) => e.modifier === r.modifier)) blocks.get(r.path).push(r);
  }
  const main = Object.keys(BLOCKS).filter((b) => blocks.has(b));
  // the rest belong to the religion's own mechanics: papacy/concessions/second_concession/harsh
  const special = [...blocks].filter(([path]) => !BLOCKS[path]).sort((a, b) => a[0].localeCompare(b[0]));
  const nameOf = (path) => {
    const parts = path.split("/").filter((p) => !["modifier", "teachings", "concessions"].includes(p)).map((p) => p.replace("concilatory", "conciliatory"));
    return humanise((parts.length > 1 ? parts.slice(1) : parts).join(", "));
  };
  const row = (name, effects) => h("li", {}, h("b", {}, name), h("span", {}, effectWords(effects)));
  return h("section", { "aria-labelledby": "grants" }, h("h2", { id: "grants" }, "What it grants"),
    h("ul.ideas.stacked", {}, main.map((b) => row(BLOCKS[b], blocks.get(b)))),
    special.length > 0 && h("details", {}, h("summary", {}, `${humanise(special[0][0].split("/")[0])}: ${count(special.length, "more set")} of effects`), h("ul.ideas.stacked", {}, special.map(([path, effects]) => row(nameOf(path), effects)))));
}

function spread(at, dates, date) {
  const most = Math.max(...dates.map((d) => Number(at.get(d).provinces || 0)), 1);
  return h("section", { "aria-labelledby": "spread" }, h("h2", { id: "spread" }, "How it changes"),
    h("div.scroll", {}, h("table.history", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Date"), h("th.wide", { scope: "col" }, "Provinces"), h("th.right", { scope: "col" }, "Development"), h("th.right", { scope: "col" }, "Countries"))),
      h("tbody", {}, dates.map((d) => {
        const x = at.get(d);
        const n = Number(x.provinces || 0);
        return h("tr", { class: d === date ? "here" : null }, h("th", { scope: "row" }, h("a", { href: `?date=${d}` }, niceDate(d))), h("td", {}, h("div.bar", { style: { "--n": n / most } }, h("span", {}, n.toLocaleString("en-GB")))),
          h("td.right", {}, Number(x.development || 0).toLocaleString("en-GB")), h("td.right", {}, Number(x.countries || 0).toLocaleString("en-GB")));
      })))),
    h("p.quiet.note", {}, "These are the game's start dates. In a playthrough, conversion and the Reformation go their own way."));
}

async function show() {
  if (!me) return null;
  const connection = await connect();
  const { dates } = connection;
  const date = chosenDate(connection);
  const [[f], world, lands, followers, effects, countries, siblings] = await Promise.all([
    ask(`SELECT * WHERE { <${me.iri}> a ont:Religion ; rdfs:label ?name . OPTIONAL { <${me.iri}> ont:colour ?colour } OPTIONAL { <${me.iri}> ont:inReligionGroup/rdfs:label ?group } } LIMIT 1`, null, ["geography"]),
    loadFaiths(date), ask(spreadQuery()), ask(followersQuery()),
    ask(`SELECT ?path ?modifier ?modifierName ?key ?effectType ?value WHERE { <${me.iri}> ont:grants ?g . ?g ont:inBlock/ont:path ?path ; ont:modifier ?modifier ; ont:value ?value . ?modifier rdfs:label ?modifierName ; ont:key ?key . OPTIONAL { ?modifier ont:effectType ?effectType } }`),
    ask(`SELECT ?c ?name ?colour WHERE { ?c ont:religion <${me.iri}> ; ont:existsAtSnapshot true ; rdfs:label ?name . OPTIONAL { ?c ont:colour ?colour } } ORDER BY ?name`, date),
    ask(`SELECT ?r ?name ?colour WHERE { <${me.iri}> ont:inReligionGroup ?g . ?r ont:inReligionGroup ?g ; rdfs:label ?name . OPTIONAL { ?r ont:colour ?colour } FILTER(?r != <${me.iri}>) } ORDER BY ?name`, null, ["geography"]),
  ]);
  if (!f) return null;
  f.colour = mute(f.colour);
  const at = new Map(dates.map((d) => [d, {}]));
  for (const r of [...lands, ...followers]) Object.assign(at.get(r.graph.split("/state-")[1]) || {}, r);
  const map = drawMap(world, { label: `Map of where ${f.name} is followed on ${niceDate(date)}`, focus: me.iri, near: new Set(), opens: "province" });
  return {
    title: f.name,
    body: [top(f, date, dates, at.get(date), map),
      h("div.two", {},
        h("div", {}, grants(effects), siblings.length > 0 && h("section", { "aria-labelledby": "group" }, h("h2", { id: "group" }, `Other ${f.group} religions`), h("ul.chips", {}, siblings.map((r) => chip(`${hrefFor(r.r)}?date=${date}`, r.name, mute(r.colour))))),
          h("section", { "aria-labelledby": "who" }, h("h2", { id: "who" }, `Countries that follow it on ${niceDate(date)}`),
            ...(countries.length ? shortList("ul.chips", countries.map((c) => chip(`${hrefFor(c.c)}?date=${date}`, c.name, mute(c.colour))), 24, ["country", "countries"]) : [h("p.quiet", {}, "None has it as a state religion.")]))),
        h("div", {}, spread(at, dates, date), mentions(me.iri, f.name))),
      dataFoot(me.path, date, false)],
  };
}

start(show, { section: "religions", missing: "There's no such religion", all: ["/religions", "See every religion"] });
