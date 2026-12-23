// A country's page, at the country's own identifier: https://eu4graph.dev/id/country/FRA
import { ID, ask, h, icon, KIND_NAMES, picker, dropdown, niceDate, textOn, hrefFor, byName, connect } from "./site.js";
import { drawMap, loadWorld } from "./map.js";
import { dateButtons, dataFoot, ideaList, start } from "./pages.js";
import { countryFacts, countryIri, datesOf, nationalIdeas, relations, tieNote } from "./countries.js";

const tag = decodeURIComponent(location.pathname.split("/").pop());

// ------------------------------------------------------------------ the top: facts and map
function top(f, dates, map) {
  const under = [f.government, ...f.reforms].filter((x, i, a) => x && a.indexOf(x) === i).join(", ");
  return h("section.country", { "aria-label": f.name, style: { "--c": f.colour, "--on": textOn(f.colour) } },
    h("div.facts", {},
      h("div", {}, h("h1", { class: f.name.length > 10 ? "long" : null }, f.name), h("p.under", {}, f.exists ? under : "Not on the map at any of the game's start dates")),
      f.ruler && h("div.ruler", {}, f.dynasty ? `Ruler, House of ${f.dynasty.replace(/^(de|di|da|von|van|zu|af) /, "")}` : "In power", h("b", {}, f.ruler),
        f.adm && h("div.skills", {}, h("span", {}, "Admin ", h("b", {}, f.adm)), h("span", {}, "Diplo ", h("b", {}, f.dip)), h("span", {}, "Military ", h("b", {}, f.mil))),
        f.heir ? `Heir: ${f.heir}` : "No heir"),
      f.exists && h("div.sums", {}, h("div", {}, h("b", {}, f.provinces.toLocaleString("en-GB")), f.provinces === 1 ? "province" : "provinces"), h("div", {}, h("b", {}, f.development.toLocaleString("en-GB")), "development")),
      dates.length > 0 && dateButtons(dates.length > 1 ? `Show ${f.name} on` : "Only on the map on", dates, f.date)),
    map);
}

// ------------------------------------------------------------------ questions about this country
async function questions(f) {
  const c = `<${countryIri(tag)}>`;
  const [events, values] = await Promise.all([
    ask(`SELECT DISTINCT ?e ?name ?key WHERE { ?e a ont:Event ; ont:condition/ont:references ${c} ; rdfs:label ?name ; ont:key ?key }`),
    ask("SELECT ?v ?name ?key WHERE { ?v a ont:DerivedValue ; rdfs:label ?name ; ont:key ?key }"),
  ]);
  events.sort(byName);
  const event = events.find((e) => e.key === "flavor_fra.3122" && tag === "FRA") || events[0];
  const listed = (rows) => () => rows.map((r) => ({ name: r.name, value: r.key, note: rows === events ? r.key : null, also: r.key }));
  const modifiers = async () => (await ask("SELECT DISTINCT ?name ?key WHERE { ?g ont:modifier ?m . ?m rdfs:label ?name ; ont:key ?key }", null, ["modifiers"])).sort(byName).map((r) => ({ name: r.name, value: r.key, also: r.key }));

  // one card: words with a picker in the middle, and a button for the answer
  const card = (kind, before, make, after, href) => {
    const show = h("a.show", {}, KIND_NAMES[kind] === "condition tree" ? "Tree" : KIND_NAMES[kind].replace(/^./, (x) => x.toUpperCase()));
    const words = h("p", {});
    const set = (value, name) => {
      show.href = href(value);
      show.setAttribute("aria-label", `${before} ${name}${after} Opens a ${KIND_NAMES[kind]}`);
      words.replaceChildren(`${before} `, make(value, name, set), after);
    };
    return { el: h("div", { "data-kind": kind }, icon(kind), words, show), set };
  };
  const pickOne = (label, options) => (value, name, set) => picker({ label, value: name, options, pick: (o) => set(o.value, o.name) });
  const cards = [];
  const add = (value, name, ...rest) => {
    const x = card(...rest);
    x.set(value, name);
    cards.push(x.el);
  };
  if (f.exists) {
    const dates = f.dates.map((d) => [d, niceDate(d)]);
    add(f.date, niceDate(f.date), "map", `Who borders ${f.name} on`, (value, _, set) => dropdown({ label: "Date", value, options: dates, pick: (d) => set(d, niceDate(d)) }), "?", (d) => `/ask?q=borders&country=${tag}&date=${d}`);
  }
  add("discipline", "discipline", "list", "What grants", pickOne("Modifier", modifiers), "?", (v) => `/ask?q=grants&modifier=${encodeURIComponent(v)}`);
  const things = [["Event", "events"], ["Decision", "decisions"], ["Mission", "missions"], ["GovernmentReform", "government reforms"]];
  add("Event", "events", "list", "Which", (value, _, set) => dropdown({ label: "Kind of thing", value, options: things, pick: (v) => set(v, Object.fromEntries(things)[v]) }), ` mention ${f.name}?`, (v) => `/ask?q=mentions&thing=${v}&country=${tag}`);
  if (event) add(event.key, event.name, "tree", "What triggers", pickOne("Event", listed(events)), "?", (v) => `/ask?q=triggers&event=${encodeURIComponent(v)}`);
  const ideas = h("div", { "data-kind": "list" }, icon("list"), h("p", {}, `What do the ideas of ${f.name} add up to?`), h("a.show", { href: `/ask?q=ideas&country=${tag}`, "aria-label": `What do the ideas of ${f.name} add up to? Opens a list` }, "List"));
  cards.push(ideas);
  add("maximum_manpower", "maximum manpower", "graph", "How is", pickOne("Value", listed(values.sort(byName))), " worked out?", (v) => `/ask?q=value&value=${encodeURIComponent(v)}`);
  return h("section.band.pale", { "aria-labelledby": "ask" }, h("h2.small", { id: "ask" }, `Ask about ${f.name}`), h("div.questions", {}, cards));
}

// ------------------------------------------------------------------ lists under the map
function ideas(groups, name) {
  return h("section", { "aria-labelledby": "ideas" }, h("h2", { id: "ideas" }, "National ideas"),
    ...(groups.length ? groups.flatMap((g, i) => [h("h3", {}, h("a", { href: hrefFor(g.iri) }, g.name)), ideaList(g)]) : [h("p.quiet", {}, `${name} has no ideas of its own. It uses a set shared by its culture or region, or the ordinary national ideas.`)]).filter(Boolean));
}

const neighbours = (people, date) => h("section", { "aria-labelledby": "near" }, h("h2", { id: "near" }, "Neighbours and allies"),
  people.length ? h("ul.chips", {}, people.map((x) => h("li", {}, h("a", { href: `/id/country/${x.tag}?date=${date}`, style: { "--c": x.colour } }, x.name, tieNote(x))))) : h("p.quiet", {}, "It borders no other country, and has no allies or subjects."));

const provincesQuery = (c) => `SELECT ?p ?name ?tax ?production ?manpower (SAMPLE(?good) AS ?goods) WHERE {
  ?p ont:owner ${c} ; rdfs:label ?name ; ont:baseTax ?tax ; ont:baseProduction ?production ; ont:baseManpower ?manpower .
  OPTIONAL { ?p ont:tradeGood/rdfs:label ?good }
} GROUP BY ?p ?name ?tax ?production ?manpower ORDER BY DESC(?tax + ?production + ?manpower) ?name`;

function provinces(rows, date) {
  const body = h("tbody", {});
  const sum = (key) => rows.reduce((n, p) => n + Number(p[key]), 0);
  const total = (p) => Number(p.tax) + Number(p.production) + Number(p.manpower);
  const row = (p) => h("tr", {}, h("th", { scope: "row" }, h("a", { href: `${hrefFor(p.p)}?date=${date}` }, p.name)), h("td.right", {}, h("b", {}, total(p))), h("td.right", {}, p.tax), h("td.right", {}, p.production), h("td.right", {}, p.manpower), h("td.right", {}, p.goods || "Unknown"));
  body.append(...rows.slice(0, 6).map(row));
  const more = rows.length > 6 && h("button.outline", { type: "button", style: { "margin-top": "16px", color: "var(--gold)" } }, `Show all ${rows.length}`);
  if (more) more.addEventListener("click", () => {
    body.append(...rows.slice(6).map(row));
    more.remove();
  });
  return h("section", { "aria-labelledby": "rich" }, h("h2", { id: "rich" }, "Most developed provinces"),
    h("div.scroll", {}, h("table", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Province"), ["Development", "Tax", "Production", "Manpower", "Goods"].map((x) => h("th.right", { scope: "col" }, x)))), body,
      h("tfoot", {}, h("tr", {}, h("th", { scope: "row" }, rows.length === 1 ? "Its only province" : `All ${rows.length} provinces`), [sum("tax") + sum("production") + sum("manpower"), sum("tax"), sum("production"), sum("manpower")].map((n) => h("td.right", {}, n.toLocaleString("en-GB"))), h("td", {}))))), more,
    h("p.quiet", {}, `Development is tax, production, and manpower added together. All of these, and the goods, are what the game starts with on ${niceDate(date)}. Events, decisions, and missions can change them as you play.`));
}

// ------------------------------------------------------------------ the page
async function show() {
  if (!/^[A-Za-z0-9_-]+$/.test(tag)) return null;
  const [{ defaultDate }, dates] = await Promise.all([connect(), datesOf(tag)]);
  const wanted = new URLSearchParams(location.search).get("date");
  const date = dates.includes(wanted) ? wanted : dates.includes(defaultDate) || !dates.length ? defaultDate : dates[0];
  const f = await countryFacts(tag, date);
  if (!f) return null;
  f.dates = dates;
  const [people, world, groups, rich, asked] = await Promise.all([f.exists ? relations(tag, date) : [], f.exists ? loadWorld(date) : null, nationalIdeas(tag),
    f.exists ? ask(provincesQuery(`<${countryIri(tag)}>`), date) : [], questions(f)]);
  const map = f.exists && drawMap(world, { label: `Map of ${f.name} and its surroundings on ${niceDate(date)}, coloured by owner`, focus: countryIri(tag) });
  return {
    title: f.name,
    body: [top(f, dates, map), asked,
      h("div.two", {}, ideas(groups, f.name), f.exists && h("div", {}, neighbours(people, date), provinces(rich, date))),
      dataFoot(`country/${tag}`, date, f.exists)],
  };
}

start(show, { section: "countries", missing: `There's no country with the tag ${tag}`, all: ["/countries", "See every country"] });
