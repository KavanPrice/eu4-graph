// Pieces shared by the pages about one thing: countries, provinces, religions, and ideas
import { ID, ask, h, dropdown, effect, inline, count, niceDate, hrefFor, byName, siteHeader, siteFooter, problem, dataPanel } from "./site.js";

let redraw = null;
export function goToDate(date) {
  const p = new URLSearchParams(location.search);
  p.set("date", date);
  history.pushState(null, "", `${location.pathname}?${p}`);
  redraw();
}

// Buttons for the first and last date and the one showing, and a list of the others
export function dateButtons(label, dates, date) {
  const buttons = [...new Set([dates[0], date, dates[dates.length - 1]])].filter((d) => dates.includes(d));
  const rest = dates.filter((d) => !buttons.includes(d));
  return h("div", {}, label, h("div.dates", {},
    buttons.sort().map((d) => h("button", { type: "button", "aria-pressed": String(d === date), onclick: () => goToDate(d) }, niceDate(d))),
    rest.length > 0 && dropdown({ label: "Other start dates", value: "", options: [["", count(rest.length, "other date")], ...rest.map((d) => [d, niceDate(d)])], pick: (d) => d && goToDate(d) })));
}

// "+5% discipline, +1 diplomatic reputation", each linked to what else grants it
export const effectWords = (effects) => effects.flatMap((e, n) => {
  const v = effect(e.value, e.key, e.effectType);
  return [n ? ", " : "", h("a", { href: hrefFor(e.modifier) }, v === "Yes" ? e.modifierName : `${v} ${inline(e.modifierName)}`)];
});

export const ideaList = (group, here) => h("ul.ideas", {}, group.ideas.map((i) => h("li", {},
  i.iri === here ? h("b", { "aria-current": "true" }, i.name) : h("a", { href: hrefFor(i.iri) }, i.name), h("span", {}, effectWords(i.effects)))));

// a list that starts short, with a button for the rest
export function shortList(tag, items, limit, noun) {
  const list = h(tag, {}, items.slice(0, limit));
  if (items.length <= limit) return [list];
  const more = h("button.outline.more-of", { type: "button" }, `Show all ${count(items.length, ...[noun].flat())}`);
  more.addEventListener("click", () => {
    list.append(...items.slice(limit));
    more.remove();
  });
  return [list, more];
}

export const chip = (href, name, colour, note) => h("li", {}, h("a", { href, style: { "--c": colour || "var(--rule)" } }, name, note && h("small", {}, note)));

// ------------------------------------------------------------------ what mentions this
const MENTIONS = { Event: ["event"], Decision: ["decision"], Mission: ["mission"], GovernmentReform: ["government reform"], Disaster: ["disaster"], EstatePrivilege: ["estate privilege"],
  Policy: ["policy", "policies"], GreatProject: ["great project"], HolyOrder: ["holy order"], CasusBelli: ["casus belli", "casus belli"] };
const mentionsQuery = (iri) => `SELECT DISTINCT ?x ?name ?type WHERE {
  { SELECT DISTINCT ?x WHERE {
    { ?c ont:references <${iri}> .
      { ?x ont:condition ?c } UNION { ?b ont:condition ?c ; ont:inSource ?x } UNION { ?o ont:condition ?c ; ont:partOf ?x } }
    UNION { ?x ont:effectReferences <${iri}> }
    UNION { ?o ont:effectReferences <${iri}> ; ont:partOf ?x }
  } }
  ?x a ?type . OPTIONAL { ?x rdfs:label ?label }
  FILTER(?type IN (${Object.keys(MENTIONS).map((t) => `ont:${t}`).join(", ")}))
  BIND(COALESCE(?label, "Unnamed") AS ?name)
}`;

// This is the slowest question on the page, so the section fills itself in once the rest is showing
export function mentions(iri, name) {
  const holder = h("div", { "aria-live": "polite" }, h("p.quiet", {}, "Looking them up…"));
  const note = h("p.quiet.note", {}, "Things whose conditions or effects name it in the game's script.");
  ask(mentionsQuery(iri)).then((rows) => {
    const kinds = Object.entries(MENTIONS).map(([type, noun]) => [noun, rows.filter((r) => r.type.endsWith(`#${type}`)).sort(byName)]).filter(([, r]) => r.length);
    note.hidden = !kinds.length;
    holder.replaceChildren(...(kinds.length ? kinds.map(([noun, found]) => h("details", { open: kinds.length === 1 && found.length < 13 }, h("summary", {}, count(found.length, ...noun)),
      ...shortList("ul.plain", found.map((r) => h("li", {}, h("a", { href: hrefFor(r.x) }, r.name))), 60, noun))) : [h("p.quiet", {}, `Nothing in the game's script names ${name}.`)]));
  }).catch((e) => holder.replaceChildren(problem(e)));
  return h("section", { "aria-labelledby": "mentions" }, h("h2", { id: "mentions" }, `What mentions ${name}`), holder, note);
}

// ------------------------------------------------------------------ the bottom of the page, and the page itself
export function dataFoot(path, date, dated = true) {
  // a query anyone can paste elsewhere, so it names the date's graph itself
  const data = dataPanel(() => (dated ? `SELECT ?property ?value WHERE {\n  GRAPH <https://eu4graph.dev/graph/state-${date}> {\n    <${ID}${path}> ?property ?value\n  }\n}`
    : `SELECT ?property ?value WHERE {\n  <${ID}${path}> ?property ?value\n}`));
  return h("section.foot", { "aria-labelledby": "data" }, h("div", {}, h("h2", { id: "data" }, "The data behind this page"),
    h("div.buttons", {}, data.button, h("a.outline", { href: `/explore?show=${encodeURIComponent(path)}${dated ? `&date=${date}` : ""}` }, "Open in graph explorer"))), data.panel);
}

// show() -> {title, body: [elements]}, or null if there's no such thing
export function start(show, { section, missing, all: [href, text] }) {
  const page = document.getElementById("page");
  let turn = 0;
  redraw = async () => {
    const mine = ++turn;
    let found;
    try {
      found = await show();
    } catch (e) {
      if (mine === turn) page.replaceChildren(problem(e));
      return;
    }
    if (mine !== turn) return;
    if (found) document.title = `${found.title}: EU4 graph`;
    page.replaceChildren(...(found ? found.body.filter(Boolean) : [h("div.all", {}, h("h1", {}, missing), h("p.after", {}, h("a", { href }, text)))]));
  };
  siteHeader(section);
  siteFooter().catch(() => {});
  window.addEventListener("popstate", redraw);
  redraw();
}

// the thing a page is about, from its address; null if it isn't something that could be in the data
export function subject() {
  const path = decodeURIComponent(location.pathname.replace(/^\/id\//, ""));
  return /[<>"{}|\\^`\s]/.test(path) ? null : { path, iri: ID + path, key: path.split("/").pop() };
}

// the date in the address, if it's one of the start dates
export const chosenDate = ({ dates, defaultDate }) => {
  const wanted = new URLSearchParams(location.search).get("date");
  return dates.includes(wanted) ? wanted : defaultDate;
};
