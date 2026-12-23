// A province's page: https://eu4graph.dev/id/province/183
import { ID, ask, connect, h, hrefFor, mute, niceDate, textOn, count, byName } from "./site.js";
import { drawMap, loadWorld } from "./map.js";
import { chip, chosenDate, dataFoot, dateButtons, mentions, shortList, start, subject } from "./pages.js";

const me = subject();

// everything said about the province on a date, as {property: [{iri, name, colour}]}
async function facts(date) {
  const rows = await ask(`SELECT DISTINCT ?property ?value ?name ?colour WHERE {
  <${me.iri}> ?property ?value .
  OPTIONAL { ?value rdfs:label ?name } OPTIONAL { ?value ont:colour ?colour }
}`, date);
  const f = {};
  for (const r of rows) (f[r.property.split("#")[1]] ||= []).push({ iri: r.value, name: r.name || r.value, colour: r.colour && mute(r.colour) });
  return f;
}

const CHANGES = ["owner", "tradeGood", "religion", "culture", "baseTax", "baseProduction", "baseManpower"];
const historyQuery = () => `SELECT ?graph ?property ?value ?name WHERE {
  VALUES ?property { ${CHANGES.map((c) => `ont:${c}`).join(" ")} }
  GRAPH ?graph { <${me.iri}> ?property ?value }
  OPTIONAL { ?value rdfs:label ?name }
}`;

const linked = (things, date) => things?.length && h("span", {}, things.map((t, i) => [i ? ", " : "", h("a", { href: `${hrefFor(t.iri)}${date ? `?date=${date}` : ""}` }, t.name)]).flat());
const words = (things) => things?.length && things.map((t) => t.name).join(", ");

// ------------------------------------------------------------------ the top
function top(f, name, date, dates, map, region) {
  const owner = f.owner?.[0];
  const colour = owner?.colour || "#41606f";
  const dev = ["baseTax", "baseProduction", "baseManpower"].map((k) => Number(f[k]?.[0].iri || 0));
  const wild = f.isImpassable ? "Impassable" : f.isLake ? "Lake" : f.isWater?.[0].iri === "true" ? "Sea" : null;
  const where = [f.inArea?.[0].name, region, f.inContinent?.[0].name].filter((x, i, a) => x && a.indexOf(x) === i).join(", ");
  const city = f.cityName?.[0].name;
  return h("section.country", { "aria-label": name, style: { "--c": colour, "--on": textOn(colour) } },
    h("div.facts", {},
      h("div", {}, h("h1", { class: name.length > 10 ? "long" : null }, name), h("p.under", {}, [wild, where].filter(Boolean).join(", ")), city && city !== name && h("p", {}, `City: ${city}`)),
      !wild && h("div.ruler", {}, owner ? "Owned by" : "Owned by nobody", owner && h("b", {}, h("a", { href: `${hrefFor(owner.iri)}?date=${date}` }, owner.name))),
      !wild && h("div", {}, h("div.sums", {}, h("div", {}, h("b", {}, dev[0] + dev[1] + dev[2]), "development")),
        h("div.skills", {}, h("span", {}, "Tax ", h("b", {}, dev[0])), h("span", {}, "Production ", h("b", {}, dev[1])), h("span", {}, "Manpower ", h("b", {}, dev[2])))),
      !wild && dateButtons(`Show ${name} on`, dates, date)),
    map);
}

function details(f, name, date, water) {
  const native = f.nativeSize?.[0].iri > 0 && `${count(f.nativeSize[0].iri * 100, "person", "people")}, ferocity ${f.nativeFerocity?.[0].iri ?? 0}, hostility ${f.nativeHostileness?.[0].iri ?? 0}`;
  const weather = [f.climate, f.winter, f.monsoon].flatMap((x) => (x ? [words(x)] : [])).join(", ");
  const others = f.core?.filter((c) => c.iri !== f.owner?.[0].iri);
  const rows = [
    ["Occupied by", f.controller?.[0].iri !== f.owner?.[0].iri && linked(f.controller, date)],
    ["Trade good", words(f.tradeGood)],
    ["Trade node", linked(f.inTradeNode)],
    ["Centre of trade", f.centreOfTrade && `Level ${f.centreOfTrade[0].iri}`],
    ["Religion", linked(f.religion, date)],
    ["Culture", words(f.culture)],
    ["Terrain", words(f.terrain)],
    ["Climate", weather],
    ["Holy Roman Empire", f.isHreMember?.[0].iri === "true" && "Yes"],
    ["Buildings", words(f.hasBuilding)],
    ["Modifiers", linked(f.hasModifier)],
    ["Also a core of", others?.length && linked(others, date)],
    ["Claimed by", linked(f.claim, date)],
    ["Natives", native],
    ["Colonial region", words(f.inColonialRegion)],
    ["Number in the files", f.provinceId?.[0].iri],
  ].filter(([, v]) => v);
  return h("section", { "aria-labelledby": "facts" }, h("h2", { id: "facts" }, water ? "Facts" : `${name} on ${niceDate(date)}`), h("dl.facts-list", {}, rows.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)])),
    !water && h("p.quiet.note", {}, "This is what the game starts with on that date. Events, decisions, and missions can change it as you play."));
}

// ------------------------------------------------------------------ how it changes
function history(rows, dates, date) {
  const at = new Map(dates.map((d) => [d, {}]));
  for (const r of rows) {
    const day = at.get(r.graph.split("/state-")[1]);
    if (day) day[r.property.split("#")[1]] = { iri: r.value, name: r.name || r.value };
  }
  let before = null;
  const body = dates.map((d) => {
    const x = at.get(d);
    const now = {
      owner: x.owner?.name || "Nobody", dev: String(["baseTax", "baseProduction", "baseManpower"].reduce((n, k) => n + Number(x[k]?.iri || 0), 0)),
      goods: x.tradeGood?.name || "Unknown", religion: x.religion?.name || "None", culture: x.culture?.name || "None",
    };
    const cell = (k, cls, content) => h("td", { class: [cls, before && before[k] !== now[k] && "changed"].filter(Boolean).join(" ") || null }, content || now[k]);
    const row = h("tr", { class: d === date ? "here" : null }, h("th", { scope: "row" }, h("a", { href: `?date=${d}` }, niceDate(d))), cell("owner", null, x.owner && h("a", { href: `${hrefFor(x.owner.iri)}?date=${d}` }, now.owner)),
      cell("dev", "right"), cell("goods"), cell("religion"), cell("culture"));
    before = now;
    return row;
  });
  return h("section", { "aria-labelledby": "history" }, h("h2", { id: "history" }, "How it changes"),
    h("div.scroll", {}, h("table.history", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Date"), h("th", { scope: "col" }, "Owner"), h("th.right", { scope: "col" }, "Development"), ["Goods", "Religion", "Culture"].map((x) => h("th", { scope: "col" }, x)))), h("tbody", {}, body))),
    h("p.quiet.note", {}, "Gold marks a change since the date before."));
}

// ------------------------------------------------------------------ what's round it
const aroundQuery = () => `SELECT DISTINCT ?p ?name ?water ?owner ?colour ?strait WHERE {
  { <${me.iri}> ont:adjacentTo ?p } UNION { ?p ont:adjacentTo <${me.iri}> } UNION { <${me.iri}> ont:straitTo ?p BIND(true AS ?strait) } UNION { ?p ont:straitTo <${me.iri}> BIND(true AS ?strait) }
  ?p rdfs:label ?name ; ont:isWater ?water .
  OPTIONAL { ?p ont:owner ?o . ?o rdfs:label ?owner . OPTIONAL { ?o ont:colour ?colour } }
}`;
function neighbours(rows, date) {
  const all = new Map();
  for (const r of rows) if (!all.has(r.p) || r.strait) all.set(r.p, r);
  const sorted = [...all.values()].sort((a, b) => (a.water === "true") - (b.water === "true") || byName(a, b));
  return sorted.length > 0 && h("section", { "aria-labelledby": "near" }, h("h2", { id: "near" }, "Next to it"),
    h("ul.chips", {}, sorted.map((r) => chip(`${hrefFor(r.p)}?date=${date}`, r.name, r.water === "true" ? "#3d7d9c" : r.colour ? mute(r.colour) : null, [r.water === "true" ? "sea" : r.owner || "unowned", r.strait && "across a strait"].filter(Boolean).join(", ")))));
}

const names = (rows) => rows.length > 0 && h("section", { "aria-labelledby": "names" }, h("h2", { id: "names" }, "What others call it"),
  h("p.quiet.note", {}, "The name changes when a country of that culture owns it."),
  ...shortList("dl.facts-list", rows.map((r) => h("div", {}, h("dt", {}, r.who), h("dd", {}, r.name))), 8, "name"));

async function show() {
  if (!me) return null;
  const connection = await connect();
  const { dates } = connection;
  const date = chosenDate(connection);
  const f = await facts(date);
  if (!f.provinceId) return null;
  const name = f.label[0].name;
  const water = f.isWater[0].iri === "true";
  const [world, rows, near, called, [region]] = await Promise.all([
    loadWorld(date), water ? [] : ask(historyQuery()), ask(aroundQuery(), date),
    ask(`SELECT ?name ?who WHERE { <${me.iri}> ont:culturalName ?n . ?n rdfs:label ?name ; ont:nameFor/rdfs:label ?who } ORDER BY ?who`),
    ask(`SELECT ?name WHERE { <${me.iri}> ont:inArea/ont:inRegion/rdfs:label ?name } LIMIT 1`),
  ]);
  const map = !water && world.provinces.some((p) => p.iri === me.iri) && drawMap(world, { label: `Map of ${name} and the provinces round it on ${niceDate(date)}, coloured by owner`, spot: me.iri, opens: "province" });
  // a few names were never written, and the game shows their placeholder
  const real = [...new Map(called.filter((r) => !/^PROVINCE\d/.test(r.name) && r.name !== name).map((r) => [`${r.who} ${r.name}`, r])).values()];
  return {
    title: name,
    body: [top(f, name, date, dates, map, region?.name),
      h("div.two", {}, h("div", {}, details(f, name, date, water), neighbours(near, date), names(real)), h("div", {}, !water && history(rows, dates, date), mentions(me.iri, name))),
      dataFoot(me.path, date, !water)],
  };
}

start(show, { section: "countries", missing: "There's no such province", all: ["/countries", "See every country"] });
