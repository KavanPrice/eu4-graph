// Every country on the map at a date, biggest first
import { connect, h, count, dropdown, matching, niceDate, textOn, siteHeader, siteFooter, problem } from "./site.js";
import { loadWorld } from "./map.js";

const $ = (id) => document.getElementById(id);
let all = [];
let date = null;

const draw = () => {
  const text = $("filter").value.trim();
  const found = text ? matching(all, text, Infinity) : all;
  $("status").textContent = text ? `${count(found.length, "country", "countries")} of ${all.length}` : `${count(all.length, "country", "countries")} on ${niceDate(date)}, biggest first`;
  $("tiles").replaceChildren(...found.map((c) => h("a", { href: `/id/country/${c.also}?date=${date}`, style: { "--c": c.colour, "--on": textOn(c.colour) } }, h("b", {}, c.name), count(c.size, "province"))));
};

async function show() {
  const world = await loadWorld(date);
  all = [...world.countries.values()].filter((c) => c.provinces.length)
    .map((c) => ({ name: c.name, also: c.iri.split("/").pop(), colour: c.colour, size: c.provinces.length }))
    .sort((a, b) => b.size - a.size || a.name.localeCompare(b.name, "en"));
  draw();
}
const failed = (e) => $("status").replaceChildren(problem(e));

siteHeader("countries");
siteFooter().catch(() => {});
try {
  const { dates, defaultDate } = await connect();
  const wanted = new URLSearchParams(location.search).get("date");
  date = dates.includes(wanted) ? wanted : defaultDate;
  $("when").append("On", dropdown({ label: "Date", value: date, options: dates.map((d) => [d, niceDate(d)]), pick: (d) => {
    date = d;
    history.replaceState(null, "", `/countries?date=${d}`);
    show().catch(failed);
  } }));
  $("filter").addEventListener("input", draw);
  await show();
} catch (e) {
  failed(e);
}
