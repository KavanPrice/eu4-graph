// What every page needs to query the SPARQL endpoint: prefixes, result parsing, and the list of graphs.

export const ONT = "https://eu4graph.dev/ontology#";
export const ID = "https://eu4graph.dev/id/";
export const GRAPH = "https://eu4graph.dev/graph/";
// where the site's own files are, whatever address the page was opened at (/id/country/FRA is a page too)
export const SITE = new URL("./", import.meta.url).href;

const KIND_PREFIXES = ["country", "province", "modifier", "area", "region", "superregion", "trade_node", "religion",
  "culture", "idea_group", "idea", "policy", "reform", "event_modifier", "static_modifier", "privilege", "event",
  "decision", "mission", "building", "terrain", "value", "define", "casus_belli", "war_goal", "peace_treaty", "unit",
  "bookmark"];
// id:country/FRA is not a legal SPARQL name, so each kind of thing gets its own prefix: country:FRA
export const PREFIXES = `PREFIX ont: <${ONT}>
PREFIX id: <${ID}>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX void: <http://rdfs.org/ns/void#>
PREFIX attr: <https://eu4graph.dev/attr#>
${KIND_PREFIXES.map((k) => `PREFIX ${k.replace(/_/g, "-")}: <${ID}${k}/>`).join("\n")}
`;

export function toTerm(b) {
  if (b.type === "uri") return { termType: "NamedNode", value: b.value };
  if (b.type === "bnode") return { termType: "BlankNode", value: b.value };
  return {
    termType: "Literal",
    value: b.value,
    language: b["xml:lang"] || "",
    datatype: { value: b.datatype || (b["xml:lang"] ? "http://www.w3.org/1999/02/22-rdf-syntax-ns#langString" : "http://www.w3.org/2001/XMLSchema#string") },
  };
}

const NT_TERM = /<([^>]*)>|_:(\S+)|"((?:[^"\\]|\\.)*)"(?:@([A-Za-z0-9-]+)|\^\^<([^>]*)>)?/g;
const unescapeNt = (x) => x.replace(/\\(u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.)/g, (_, e) =>
  e.length > 1 ? String.fromCodePoint(parseInt(e.slice(1), 16)) : ({ n: "\n", t: "\t", r: "\r", b: "\b", f: "\f" }[e] ?? e));

function parseNTriples(text) {
  const quads = [];
  for (const line of text.split("\n")) {
    if (!line.trim() || line.startsWith("#")) continue;
    const terms = [];
    for (const m of line.matchAll(NT_TERM)) {
      if (m[1] !== undefined) terms.push({ termType: "NamedNode", value: m[1] });
      else if (m[2] !== undefined) terms.push({ termType: "BlankNode", value: m[2] });
      else terms.push({ termType: "Literal", value: unescapeNt(m[3]), language: m[4] || "", datatype: { value: m[5] || "http://www.w3.org/2001/XMLSchema#string" } });
      if (terms.length === 3) break;
    }
    if (terms.length === 3) quads.push({ subject: terms[0], predicate: terms[1], object: terms[2] });
  }
  return quads;
}

// Returns a boolean (ASK), an array of Map(var -> term) (SELECT), or an array of quads (CONSTRUCT)
export async function sparql(endpoint, text, graphs = [], namedGraphs = graphs) {
  const body = new URLSearchParams();
  body.append("query", text);
  for (const g of graphs) body.append("default-graph-uri", g);
  for (const g of namedGraphs) body.append("named-graph-uri", g);
  const r = await fetch(endpoint, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      Accept: "application/sparql-results+json, application/n-triples;q=0.9",
    },
    body,
  });
  if (!r.ok) throw new Error(`The SPARQL server answered ${r.status}: ${(await r.text()).slice(0, 400)}`);
  const type = r.headers.get("content-type") || "";
  if (type.includes("json")) {
    const j = await r.json();
    if ("boolean" in j) return j.boolean;
    return j.results.bindings.map((b) => new Map(Object.entries(b).map(([k, v]) => [k, toTerm(v)])));
  }
  return parseNTriples(await r.text());
}

// The provenance graph lists every graph in the dataset, and which of them are snapshots of which date
export async function describeDataset(endpoint) {
  const rows = await sparql(endpoint, PREFIXES + `SELECT ?d ?n ?date ?default ?version ?build WHERE {
    ?d a void:Dataset ; void:triples ?n .
    OPTIONAL { ?d ont:snapshotDate ?date } OPTIONAL { ?d ont:isDefaultSnapshot ?default }
    OPTIONAL { ?d ont:gameVersion ?version } OPTIONAL { ?d <http://www.w3.org/ns/prov#wasGeneratedBy> ?build } }`, [GRAPH + "dataset"]);
  const info = { graphs: [GRAPH + "dataset"], triples: 0, dates: [], defaultDate: null, version: null, built: null };
  for (const r of rows) {
    info.graphs.push(GRAPH + r.get("d").value.split("/").pop());
    info.triples += Number(r.get("n").value);
    const date = r.get("date")?.value;
    if (date) info.dates.push(date);
    if (r.get("default")?.value === "true") info.defaultDate = date;
    info.version ||= r.get("version")?.value;
    const stamp = r.get("build")?.value.match(/(\d{4})(\d\d)(\d\d)T/);
    if (stamp) info.built = `${stamp[1]}-${stamp[2]}-${stamp[3]}`;
  }
  info.dates = [...new Set(info.dates)].sort();
  info.defaultDate ||= info.dates[0] || null;
  return info;
}

// Everything except the state graphs of other dates
export const graphsFor = (graphs, date) => graphs.filter((g) => !g.startsWith(`${GRAPH}state-`) || g === `${GRAPH}state-${date}`);
