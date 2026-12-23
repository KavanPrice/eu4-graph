// Facts about a country on a date, shared by the ask and country pages
import { ID, ask, h, mute, count } from "./site.js";

export const countryIri = (tag) => `${ID}country/${tag}`;
export const tagOf = (iri) => iri.replace(`${ID}country/`, "");

export const countriesOn = async (date) => (await ask(`SELECT ?c ?name WHERE { ?c ont:existsAtSnapshot true ; rdfs:label ?name } ORDER BY ?name`, date))
  .map((r) => ({ name: r.name, note: tagOf(r.c), also: tagOf(r.c), value: tagOf(r.c) }));

// the dates a country exists on
export const datesOf = async (tag) => (await ask(`SELECT ?g WHERE { GRAPH ?g { <${countryIri(tag)}> ont:existsAtSnapshot true } }`))
  .map((r) => r.g.split("/state-")[1]).filter(Boolean).sort();

export async function countryFacts(tag, date) {
  const c = `<${countryIri(tag)}>`;
  const [[main], [land], cultures, reforms] = await Promise.all([
    ask(`SELECT * WHERE {
  ${c} rdfs:label ?name .
  OPTIONAL { ${c} ont:colour ?colour }
  OPTIONAL { ${c} ont:existsAtSnapshot ?exists }
  OPTIONAL { ${c} ont:government ?g . ?g rdfs:label ?government }
  OPTIONAL { ${c} ont:capital/rdfs:label ?capital }
  OPTIONAL { ${c} ont:religion/rdfs:label ?religion }
  OPTIONAL { ${c} ont:technologyGroup/rdfs:label ?technology }
  OPTIONAL { ${c} ont:ruler ?r . ?r rdfs:label ?ruler .
    OPTIONAL { ?r ont:adm ?adm ; ont:dip ?dip ; ont:mil ?mil } OPTIONAL { ?r ont:dynasty ?dynasty } }
  OPTIONAL { ${c} ont:heir/rdfs:label ?heir }
} LIMIT 1`, date),
    ask(`SELECT (COUNT(?p) AS ?provinces) (SUM(?a + ?b + ?e) AS ?development) WHERE {
  ?p ont:owner ${c} ; ont:baseTax ?a ; ont:baseProduction ?b ; ont:baseManpower ?e }`, date),
    ask(`SELECT ?name WHERE { ${c} ont:primaryCulture/rdfs:label ?name }`, date),
    ask(`SELECT ?name ?file WHERE { ${c} ont:hasReform ?r . ?r rdfs:label ?name . OPTIONAL { ?r ont:definedIn ?file } } ORDER BY ?name`, date),
  ]);
  if (!main) return null;
  // the history files never take reforms away when a government falls, so a republic can still list the monarchy's;
  // each kind of government has its own reform file (02_government_reforms_republics.txt)
  const kind = main.g?.split("/").pop().slice(0, 4);
  const current = reforms.filter((r) => kind && r.file?.split("/").pop().includes(kind));
  return {
    ...main, tag, date, colour: mute(main.colour), exists: main.exists === "true",
    culture: cultures.map((r) => r.name).join(", "), reforms: (current.length ? current : reforms).map((r) => r.name),
    provinces: Number(land?.provinces || 0), development: Math.round(Number(land?.development || 0)),
  };
}

// everyone a country borders, rules, answers to, or is allied with
export async function relations(tag, date) {
  const c = `<${countryIri(tag)}>`;
  const rows = await ask(relationsQuery(c), date);
  const all = new Map();
  for (const r of rows) {
    const x = all.get(r.x) || { iri: r.x, tag: tagOf(r.x), name: r.name, colour: mute(r.colour), ties: new Set(), borders: false };
    if (r.tie === "border") x.borders = true;
    else x.ties.add(r.tie);
    if (r.type) x.type = r.type.toLowerCase();
    all.set(r.x, x);
  }
  const order = (x) => (x.ties.has("overlord") ? 0 : x.ties.has("subject") ? 1 : x.ties.has("ally") ? 2 : 3);
  return [...all.values()].sort((a, b) => order(a) - order(b) || a.name.localeCompare(b.name, "en"));
}

export const relationsQuery = (c) => `SELECT DISTINCT ?tie ?x ?name ?colour ?type WHERE {
  { ${c} ont:bordersCountry ?x BIND("border" AS ?tie) }
  UNION { ${c} ont:overlordOf ?x BIND("subject" AS ?tie) }
  UNION { ?x ont:overlordOf ${c} BIND("overlord" AS ?tie) }
  UNION { ${c} ont:alliedWith ?x BIND("ally" AS ?tie) }
  ?x rdfs:label ?name . OPTIONAL { ?x ont:colour ?colour }
  OPTIONAL {
    { ?relation ont:overlord ${c} ; ont:subject ?x } UNION { ?relation ont:subject ${c} ; ont:overlord ?x }
    ?relation ont:subjectType/rdfs:label ?type
  }
}`;

// What a neighbour is to the country: "ally", "overlord (vassal)", or a kind of subject with "subject" underneath,
// since not every kind's name (appanage, eyalet, ...) says that it is one
export const tieNote = (x) => x.ties.size > 0 && h("small", {}, [...x.ties].flatMap((t, i) => [i > 0 && ", ",
  t === "subject" && x.type ? h("span", {}, x.type, h("i", {}, "subject")) : t === "overlord" && x.type ? `overlord (${x.type})` : t]));

// The ideas of the groups that `which` picks out, with what each one grants
const ideasOf = (which) => `SELECT DISTINCT ?group ?idea ?key ?effectType ?modifier ?modifierName ?value WHERE {
  ${which}
  ?idea ont:partOf ?group ; ont:grants ?g .
  ?g ont:modifier ?modifier ; ont:value ?value .
  ?modifier rdfs:label ?modifierName ; ont:key ?key . OPTIONAL { ?modifier ont:effectType ?effectType }
}`;
// National ideas: groups whose condition names the country. A few countries have more than one set.
const nationalTo = (c) => `?group a ont:IdeaGroup ; ont:national true ; ont:condition/ont:references ${c} .`;
const justGroup = (iri) => `VALUES ?group { <${iri}> }`;
export const ideasQuery = (c) => ideasOf(nationalTo(c));
// every idea of the groups, with its name and place, including the few that grant nothing
const membersQuery = (which) => `SELECT DISTINCT ?group ?groupName ?idea ?name ?role ?index WHERE {
  ${which}
  ?group rdfs:label ?groupName . ?idea ont:partOf ?group ; rdfs:label ?name .
  OPTIONAL { ?idea ont:ideaRole ?role } OPTIONAL { ?idea ont:ideaIndex ?index }
}`;

// An idea shared by several groups has a place in each one's list, and the data doesn't say which place is whose.
// But every place holds one idea, so the ones with a single place settle the rest.
function inOrder(ideas) {
  const places = new Map();
  const taken = new Set();
  const byChoice = [...ideas].sort((a, b) => a.places.size - b.places.size);
  const settle = (i) => {
    if (i === byChoice.length) return true;
    for (const p of byChoice[i].places) {
      if (taken.has(p)) continue;
      taken.add(p);
      places.set(byChoice[i], p);
      if (settle(i + 1)) return true;
      taken.delete(p);
    }
    return false;
  };
  if (!settle(0)) for (const x of ideas) places.set(x, Math.min(...x.places));
  return [...ideas].sort((a, b) => places.get(a) - places.get(b));
}

const ROLES = { traditions: ["Traditions", -1], ambition: ["Ambition", 98], bonus: ["Bonus for finishing", 99] };
async function ideaGroups(which) {
  const [members, grants] = await Promise.all([ask(membersQuery(which)), ask(ideasOf(which))]);
  const groups = new Map();
  for (const r of members) {
    if (!groups.has(r.group)) groups.set(r.group, { iri: r.group, name: r.groupName, ideas: new Map() });
    const { ideas } = groups.get(r.group);
    if (!ideas.has(r.idea)) ideas.set(r.idea, { iri: r.idea, name: ROLES[r.role]?.[0] || r.name, places: new Set(), effects: [] });
    ideas.get(r.idea).places.add(ROLES[r.role]?.[1] ?? Number(r.index || 50));
  }
  for (const r of grants) groups.get(r.group)?.ideas.get(r.idea)?.effects.push(r);
  // the ordinary set comes first: its name is the shorter one ("French Ideas", "Revolutionary French Ideas")
  return [...groups.values()].map((g) => ({ ...g, ideas: inOrder([...g.ideas.values()]) })).sort((a, b) => a.name.length - b.name.length);
}
export const nationalIdeas = (tag) => ideaGroups(nationalTo(`<${countryIri(tag)}>`));
export const oneGroup = async (iri) => (await ideaGroups(justGroup(iri)))[0];

// what a group's ideas come to: [{modifier, modifierName, key, effectType, total, from}]
export function ideaTotals(group) {
  const totals = new Map();
  for (const idea of group.ideas) {
    for (const e of idea.effects) {
      const t = totals.get(e.modifier) || { ...e, total: 0, from: [] };
      t.total += e.value === "true" ? NaN : Number(e.value);
      t.from.push(idea.name);
      totals.set(e.modifier, t);
    }
  }
  return [...totals.values()];
}

export const landText = (f) => `${count(f.provinces, "province")}, ${f.development.toLocaleString("en-GB")} development`;
