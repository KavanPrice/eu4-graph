// The home page: the map, a search box for everything, a few questions, and some countries to start from
import { connect, h, icon, KIND_NAMES, count, niceDate, textOn, siteHeader, siteFooter, siteSearch, problem } from "./site.js";
import { drawMap, loadWorld } from "./map.js";
import { countryIri } from "./countries.js";

const $ = (id) => document.getElementById(id);
const CARDS = [
  ["list", "q=grants&modifier=discipline", ["What grants ", ["discipline"], "?"]],
  ["map", "q=borders&country=BUR", ["Who borders ", ["Burgundy"], " on ", ["11 Nov 1444"], "?"]],
  ["tree", "q=triggers&event=flavor_fra.3122", ["What triggers ", ["The Fronde in France"], "?"]],
  ["graph", "q=value&value=maximum_manpower", ["How is ", ["maximum manpower"], " worked out?"]],
];
const COUNTRIES = ["FRA", "ENG", "CAS", "BUR", "HAB", "TUR", "POL", "MOS", "VEN", "POR", "MNG", "VIJ"];
const EUROPE = { x1: 2690, x2: 3620, y1: -1640, y2: -1290 };

siteHeader("home", { search: false });
siteFooter().catch(() => {});

const { list, submit } = siteSearch($("everything"));
$("everything").after(list);
$("find").addEventListener("submit", (e) => {
  e.preventDefault();
  submit().catch((x) => $("find").append(problem(x)));
});

$("cards").append(...CARDS.map(([kind, query, words]) => h("a", { href: `/ask?${query}`, "data-kind": kind },
  h("b", {}, words.map((w) => (Array.isArray(w) ? h("u", { class: /\d/.test(w[0]) ? "whole" : null }, w[0]) : w))), h("span", {}, icon(kind), `Opens a ${KIND_NAMES[kind]}`))));

try {
  const { defaultDate } = await connect();
  const world = await loadWorld(defaultDate);
  const year = defaultDate.slice(0, 4);
  $("map").replaceWith(drawMap(world, { label: `Map of Europe on ${niceDate(defaultDate)}, one patch for each province, coloured by the country that owns it`, frame: EUROPE, controls: false }));
  $("tiles").append(...COUNTRIES.map((tag) => world.countries.get(countryIri(tag))).filter((c) => c?.provinces.length).map((c) => h("a", { href: `/id/country/${c.iri.split("/").pop()}`, style: { "--c": c.colour, "--on": textOn(c.colour) } },
    h("b", {}, c.name), `${count(c.provinces.length, "province")} in ${year}`)));
} catch (e) {
  $("tiles").append(problem(e));
}
