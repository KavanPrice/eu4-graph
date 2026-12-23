// The pages of idea groups and of single ideas: /id/idea_group/FRA_ideas and /id/idea/estates_general
import { ask, h, hrefFor, icon, inline, mute, textOn, count, effect, byName } from "./site.js";
import { ideaTotals, oneGroup } from "./countries.js";
import { conditionTrees, renderCondition } from "./conditions.js";
import { chip, dataFoot, effectWords, ideaList, mentions, shortList, start, subject } from "./pages.js";
import { CATEGORIES } from "./ideas.js";

const me = subject();
const single = me?.path.startsWith("idea/");

const groupFacts = async (iri) => (await ask(`SELECT * WHERE { <${iri}> a ont:IdeaGroup ; rdfs:label ?name . OPTIONAL { <${iri}> ont:national ?national } OPTIONAL { <${iri}> ont:category ?category } } LIMIT 1`))[0];
// the countries a national group names outright; the ones for a culture or region name none
const owners = (iri) => ask(`SELECT DISTINCT ?c ?name ?colour WHERE { <${iri}> ont:condition/ont:references ?c . ?c a ont:Country ; rdfs:label ?name . OPTIONAL { ?c ont:colour ?colour } } ORDER BY ?name`);
const colourOf = (f, people) => (f.category ? CATEGORIES[f.category].colour : people.length === 1 ? mute(people[0].colour) : "#3f5a9e");

const banner = (kind, name, colour, ...rest) => h("section.banner", { "aria-label": name, style: { "--c": colour, "--on": textOn(colour) } }, h("p", {}, kind), h("h1", {}, name), ...rest);

function whoGets(trees, people, f) {
  const real = trees.filter((t) => t.children.length || t.type === "TriggerCall");
  return h("section", { "aria-labelledby": "who" }, h("h2", { id: "who" }, f.category ? "Who can take them" : "Who gets them"),
    people.length > 0 && h("ul.chips", {}, people.map((c) => chip(hrefFor(c.c), c.name, mute(c.colour)))),
    real.length ? h("div.condition.paper", {}, real.map((t) => renderCondition(t)))
      : h("p.quiet", {}, f.category ? "Any country, once it has the technology for another idea group." : "Every country that has no other set of national ideas."));
}

function totals(group) {
  const rows = ideaTotals(group).sort(byModifier);
  return h("section", { "aria-labelledby": "totals" }, h("h2", { id: "totals" }, "What they add up to"),
    h("div.scroll", {}, h("table", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Modifier"), h("th.right", { scope: "col" }, "In total"))),
      h("tbody", {}, rows.map((t) => h("tr", {}, h("th", { scope: "row" }, h("a", { href: hrefFor(t.modifier) }, t.modifierName)), h("td.right", {}, h("b", {}, Number.isNaN(t.total) ? "Yes" : effect(String(t.total), t.key, t.effectType)))))))));
}
const byModifier = (a, b) => a.modifierName.localeCompare(b.modifierName, "en");

// policies: open to a country that has finished both of two idea groups
async function policies(iri) {
  const rows = await ask(`SELECT DISTINCT ?p ?name ?other ?otherName WHERE {
  ?p a ont:Policy ; rdfs:label ?name ; ont:condition/ont:references <${iri}> , ?other .
  ?other a ont:IdeaGroup ; rdfs:label ?otherName . FILTER(?other != <${iri}>)
}`);
  const all = new Map();
  for (const r of rows.sort(byName)) (all.get(r.p) || all.set(r.p, { ...r, others: [] }).get(r.p)).others.push(r);
  return all.size > 0 && h("section", { "aria-labelledby": "policies" }, h("h2", { id: "policies" }, "Policies it opens"),
    h("ul.ideas", {}, [...all.values()].map((p) => h("li", {}, h("a", { href: hrefFor(p.p) }, p.name), h("span", {}, "with ", p.others.map((o, i) => [i ? " or " : "", h("a", { href: hrefFor(o.other) }, o.otherName)]).flat())))));
}

async function showGroup() {
  const f = await groupFacts(me.iri);
  if (!f) return null;
  const [group, trees, people, open] = await Promise.all([oneGroup(me.iri), conditionTrees(me.iri), owners(me.iri), f.category ? policies(me.iri) : null]);
  return {
    title: f.name,
    body: [banner(f.category ? `${CATEGORIES[f.category].name} idea group` : "National ideas", f.name, colourOf(f, people)),
      h("div.two", {},
        h("div", {}, h("section", { "aria-labelledby": "ideas" }, h("h2", { id: "ideas" }, "The ideas, in order"), ideaList(group)), whoGets(trees, people, f), open),
        h("div", {}, totals(group), mentions(me.iri, f.name))),
      dataFoot(me.path, null, false)],
  };
}

async function showIdea() {
  const [[f], places] = await Promise.all([
    ask(`SELECT * WHERE { <${me.iri}> a ont:Idea ; rdfs:label ?name . OPTIONAL { <${me.iri}> ont:description ?text } } LIMIT 1`),
    ask(`SELECT ?group WHERE { <${me.iri}> ont:partOf ?group }`),
  ]);
  if (!f) return null;
  const groups = await Promise.all(places.map(async ({ group }) => ({ ...(await groupFacts(group)), iri: group, people: await owners(group), ...(await oneGroup(group)) })));
  groups.sort((a, b) => b.people.length - a.people.length || byName(a, b));
  const idea = groups[0].ideas.find((i) => i.iri === me.iri);
  const place = groups[0].ideas.filter((i) => !["Traditions", "Ambition", "Bonus for finishing"].includes(i.name)).indexOf(idea) + 1;
  const kind = place ? `Idea ${place} of 7 in ${groups[0].name}` : `Part of ${groups[0].name}`;
  return {
    title: f.name,
    body: [banner(kind, f.name, colourOf(groups[0], groups[0].people),
      h("p.grants", {}, idea.effects.length ? effectWords(idea.effects) : "It grants no modifiers: what it does is built into the game."),
      f.text && h("p.text", {}, f.text)),
    idea.effects.length > 0 && h("section.band.pale", { "aria-labelledby": "ask" }, h("h2.small", { id: "ask" }, "Ask about what it grants"),
      h("div.questions", {}, idea.effects.map((e) => h("div", { "data-kind": "list" }, icon("list"), h("p", {}, `What else grants ${inline(e.modifierName)}?`), h("a.show", { href: hrefFor(e.modifier), "aria-label": `What else grants ${inline(e.modifierName)}? Opens a list` }, "List"))))),
    h("div.two", {},
      h("div", {}, groups.slice(0, 6).map((g) => h("section", {}, h("h2", {}, h("a", { href: hrefFor(g.iri) }, g.name)), ideaList(g, me.iri)))),
      h("div", {}, h("section", { "aria-labelledby": "who" }, h("h2", { id: "who" }, "Who can have it"),
        ...shortList("ul.chips", groups.flatMap((g) => (g.people.length ? g.people.map((c) => chip(hrefFor(c.c), c.name, mute(c.colour))) : [chip(hrefFor(g.iri), g.name, colourOf(g, []), g.category ? "any country" : g.national === "true" && "shared set")])), 24, ["country", "countries"])),
      mentions(me.iri, f.name))),
    dataFoot(me.path, null, false)],
  };
}

start(() => (me ? (single ? showIdea() : showGroup()) : null), { section: "ideas", missing: "There are no such ideas", all: ["/ideas", "See every idea group"] });
