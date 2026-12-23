// Every religion on a map of the world, and in a list by group
import { ask, connect, h, hrefFor, count, dropdown, niceDate, textOn, siteHeader, siteFooter, problem } from "./site.js";
import { drawMap, loadFaiths, WORLD } from "./map.js";
import { chosenDate } from "./pages.js";

const $ = (id) => document.getElementById(id);
let date = null;

async function show() {
  const [world, groups] = await Promise.all([loadFaiths(date), ask("SELECT ?r ?group WHERE { ?r a ont:Religion ; ont:inReligionGroup/rdfs:label ?group } ORDER BY ?group", null, ["geography"])]);
  const map = drawMap(world, { label: `Map of the world on ${niceDate(date)}, each province coloured by its religion`, frame: WORLD, world: true });
  map.id = "map";
  $("map").replaceWith(map);
  const by = new Map();
  for (const r of groups) (by.get(r.group) || by.set(r.group, []).get(r.group)).push(world.countries.get(r.r));
  const size = (list) => list.reduce((n, r) => n + r.provinces.length, 0);
  $("status").textContent = `Provinces following each on ${niceDate(date)}`;
  $("groups").replaceChildren(...[...by].sort((a, b) => size(b[1]) - size(a[1])).map(([name, list]) => h("section", {}, h("h2", {}, name),
    h("div.tiles", {}, list.sort((a, b) => b.provinces.length - a.provinces.length || a.name.localeCompare(b.name, "en")).map((r) => h("a", { href: `${hrefFor(r.iri)}?date=${date}`, style: { "--c": r.colour, "--on": textOn(r.colour) } },
      h("b", {}, r.name), r.provinces.length ? count(r.provinces.length, "province") : "No provinces"))))));
}
const failed = (e) => $("status").replaceChildren(problem(e));

siteHeader("religions");
siteFooter().catch(() => {});
try {
  const connection = await connect();
  date = chosenDate(connection);
  $("when").append("On", dropdown({ label: "Date", value: date, options: connection.dates.map((d) => [d, niceDate(d)]), pick: (d) => {
    date = d;
    history.replaceState(null, "", `/religions?date=${d}`);
    show().catch(failed);
  } }));
  await show();
} catch (e) {
  failed(e);
}
