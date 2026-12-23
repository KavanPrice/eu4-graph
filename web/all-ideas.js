// Every idea group: the ones any country can take, then every set of national ideas
import { ask, h, hrefFor, count, matching, mute, textOn, byName, siteHeader, siteFooter, problem } from "./site.js";
import { CATEGORIES } from "./ideas.js";

const $ = (id) => document.getElementById(id);
const tile = (g) => h("a", { href: hrefFor(g.iri), style: { "--c": g.colour, "--on": textOn(g.colour) } }, h("b", {}, g.name), g.who);

siteHeader("ideas");
siteFooter().catch(() => {});
try {
  const [rows, owners] = await Promise.all([
    ask("SELECT ?g ?name ?category WHERE { ?g a ont:IdeaGroup ; rdfs:label ?name . OPTIONAL { ?g ont:category ?category } }", null, ["modifiers"]),
    ask(`SELECT DISTINCT ?g ?country ?countryName ?colour WHERE {
  ?g a ont:IdeaGroup ; ont:condition/ont:references ?country . ?country a ont:Country ; rdfs:label ?countryName ; ont:colour ?colour
}`, null, ["modifiers", "geography"]),
  ]);
  const groups = new Map(rows.map((r) => [r.g, { iri: r.g, name: r.name, category: r.category, countries: [] }]));
  for (const r of owners) groups.get(r.g)?.countries.push(r);
  const all = [...groups.values()].sort(byName);
  $("basic").append(...Object.entries(CATEGORIES).map(([key, c]) => h("section", {}, h("h2", {}, c.name), h("div.tiles.small", {}, all.filter((g) => g.category === key).map((g) => tile({ ...g, name: g.name.replace(/ Ideas$/, ""), colour: c.colour }))))));
  const national = all.filter((g) => !g.category).map((g) => ({
    ...g, colour: g.countries.length === 1 ? mute(g.countries[0].colour) : "#3f5a9e", also: g.countries.map((c) => c.countryName).join(" "),
    who: g.countries.length === 1 ? g.countries[0].countryName : g.countries.length ? count(g.countries.length, "country", "countries") : /default_ideas$/.test(g.iri) ? "For everyone else" : "Shared",
  }));
  const draw = () => {
    const text = $("filter").value.trim();
    const found = text ? matching(national, text, Infinity) : national;
    $("status").textContent = text ? `${count(found.length, "set")} of ${national.length}` : count(national.length, "set");
    $("tiles").replaceChildren(...found.map(tile));
  };
  $("filter").addEventListener("input", draw);
  draw();
} catch (e) {
  $("status").replaceChildren(problem(e));
}
