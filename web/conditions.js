// Turns a condition's logic tree into plain sentences. Common triggers have wording of their own; the rest are
// spelled out from their script names, so nothing is left out.
import { ask, h, hrefFor, humanise, inline, ID } from "./site.js";

export const conditionQuery = (iri) => `SELECT * WHERE {
  <${iri}> ont:condition/ont:root ?root .
  ?root ont:operand* ?node . ?node a ?type .
  OPTIONAL { ?parent ont:operand ?node }
  OPTIONAL { ?node ont:position ?position }
  OPTIONAL { ?node ont:key ?key }
  OPTIONAL { ?node ont:argument ?argument }
  OPTIONAL { ?node ont:argumentRef ?ref . OPTIONAL { ?ref rdfs:label ?refName } }
  OPTIONAL { ?node ont:comparison ?comparison }
  OPTIONAL { ?node ont:scopeKey ?scope . OPTIONAL { ?node ont:scopeTarget/rdfs:label ?scopeName } }
  OPTIONAL { ?node ont:amount ?amount }
  OPTIONAL { ?node ont:script ?script }
}`;

// [{type, key, ..., children}]: one tree per condition
export async function conditionTrees(iri) {
  const nodes = new Map();
  for (const r of await ask(conditionQuery(iri))) {
    if (!nodes.has(r.node)) nodes.set(r.node, { ...r, type: r.type.split("#")[1], children: [] });
  }
  const roots = [];
  for (const n of nodes.values()) (nodes.get(n.parent)?.children || roots).push(n);
  for (const n of nodes.values()) n.children.sort((a, b) => Number(a.position) - Number(b.position));
  return roots;
}

// ------------------------------------------------------------------ wording
const WHO = { ROOT: "this country", root: "this country", THIS: "this country", FROM: "the country behind it", PREV: "the one above", OWNER: "its owner", CAPITAL: "the capital's" };
const is = (what) => (a, no) => [`${what} ${no ? "isn't" : "is"} `, /^(this|the) country/.test(a) && !/^The (country|owner|controller|ruler)$/.test(what) ? `${a}'s` : a];
const has = (what) => (a, no) => [no ? `Doesn't have ${what} ` : `Has ${what} `, a];
const least = (what, unit = "") => (a, no) => [`${what} is ${no ? "below" : "at least"} ${a}${unit}`];
const yes = (yesText, noText) => (a, no) => [(a === "yes") !== no ? yesText : noText];
const does = (yesText, noText) => (a, no) => [`${no ? noText : yesText} `, a];

const PHRASES = {
  tag: is("The country"), was_tag: does("Used to be", "Never was"), exists: (a, no) => (a === "yes" || a === "no" ? [(a === "yes") !== no ? "Exists" : "Doesn't exist"] : [a, no ? " doesn't exist" : " exists"]),
  is_year: (a, no) => [no ? `The year is before ${a}` : `The year is ${a} or later`],
  // months count from 0 in script
  is_month: (a, no) => [`The month is ${no ? "before " : ""}${["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][Number(a)] || a}${no ? "" : " or later"}`],
  has_dlc: (a, no) => [no ? "Playing without the DLC " : "Playing with the DLC ", a],
  religion: is("Religion"), religion_group: is("Religious group"), secondary_religion: is("Secondary religion"), government: is("Government"), culture: is("Culture"),
  primary_culture: is("Primary culture"), culture_group: is("Culture group"), accepted_culture: does("Accepts the culture", "Doesn't accept the culture"),
  technology_group: is("Technology group"), current_age: is("The age"), dynasty: is("The ruling dynasty"), trade_goods: is("Trade good"), continent: is("Continent"),
  region: is("Region"), superregion: is("Super-region"), area: is("Area"), province_id: is("The province"), has_terrain: is("Terrain"), has_climate: is("Climate"),
  has_reform: has("the government reform"), has_idea_group: has("the idea group"), has_idea: has("the idea"), has_institution: has("the institution"),
  has_building: has("the building"), has_estate: has("the estate"), has_estate_privilege: has("the estate privilege"), has_country_modifier: has("the modifier"),
  has_province_modifier: has("the province modifier"), has_ruler_modifier: has("the ruler modifier"), has_disaster: has("the disaster"), has_opinion_modifier: has("the opinion modifier"),
  has_church_aspect: has("the church aspect"), has_mission: has("the mission"), advisor: has("an advisor:"), has_personal_deity: has("the personal deity"),
  has_country_flag: (a, no) => [no ? "This hasn't happened to it: " : "This has happened to it: ", a], has_global_flag: (a, no) => [no ? "This hasn't happened in the world: " : "This has happened in the world: ", a],
  has_province_flag: (a, no) => [no ? "This hasn't happened to the province: " : "This has happened to the province: ", a],
  has_ruler_flag: (a, no) => [no ? "This hasn't happened to the ruler: " : "This has happened to the ruler: ", a],
  has_government_attribute: has("the government feature"), has_government_mechanic: has("the government mechanic"), mission_completed: does("Completed the mission", "Hasn't completed the mission"),
  owns: does("Owns", "Doesn't own"), owns_core_province: does("Owns, with a core, ", "Doesn't own with a core:"), owned_by: is("The owner"), controlled_by: is("The controller"),
  is_core: does("Is a core of", "Isn't a core of"), is_claim: does("Is claimed by", "Isn't claimed by"), has_discovered: does("Has been discovered by, or has discovered, ", "Hasn't been discovered by, or hasn't discovered, "),
  war_with: does("Is at war with", "Isn't at war with"), alliance_with: does("Is allied with", "Isn't allied with"), truce_with: does("Has a truce with", "Has no truce with"),
  is_rival: does("Is a rival of", "Isn't a rival of"), is_neighbor_of: does("Borders", "Doesn't border"), is_subject_of: does("Is a subject of", "Isn't a subject of"), vassal_of: does("Is a vassal of", "Isn't a vassal of"),
  junior_union_with: does("Is the junior partner in a union with", "Isn't the junior partner in a union with"), senior_union_with: does("Is the senior partner in a union with", "Isn't the senior partner in a union with"),
  is_colonial_nation_of: does("Is a colonial nation of", "Isn't a colonial nation of"), knows_country: does("Knows of", "Doesn't know of"), marriage_with: does("Has a royal marriage with", "Has no royal marriage with"),
  is_subject_of_type: is("The kind of subject"), is_religion_enabled: (a, no) => ["The religion ", a, no ? " hasn't appeared yet" : " has appeared"], is_institution_enabled: (a, no) => ["The institution ", a, no ? " hasn't appeared yet" : " has appeared"],
  is_at_war: yes("Is at war", "Isn't at war"), has_regency: yes("Has a regency", "Doesn't have a regency"), has_consort_regency: yes("The consort is regent", "The consort isn't regent"), is_capital: yes("Is the capital", "Isn't the capital"),
  is_lesser_in_union: yes("Is the junior partner in a union", "Isn't the junior partner in a union"), is_subject: yes("Is a subject of another country", "Isn't a subject of another country"),
  is_free_or_tributary_trigger: yes("Is independent, or only a tributary", "Is a subject"), has_heir: (a, no) => (a === "yes" || a === "no" ? [(a === "yes") !== no ? "Has an heir" : "Has no heir"] : [`The heir ${no ? "isn't" : "is"} `, a]),
  has_ruler: is("The ruler"), has_consort: yes("The ruler has a consort", "The ruler has no consort"), is_female: yes("The ruler is a woman", "The ruler is a man"), is_state: yes("Is in a full state", "Isn't in a full state"),
  is_empty: yes("Is uncolonised", "Is colonised"), is_city: yes("Is a city", "Isn't a city"), is_colony: yes("Is a colony", "Isn't a colony"), is_colonial_nation: yes("Is a colonial nation", "Isn't a colonial nation"),
  is_emperor: yes("Is the Holy Roman Emperor", "Isn't the Holy Roman Emperor"), is_emperor_of_china: yes("Is the Emperor of China", "Isn't the Emperor of China"), is_part_of_hre: yes("Is in the Holy Roman Empire", "Isn't in the Holy Roman Empire"),
  is_elector: yes("Is an elector", "Isn't an elector"), has_port: yes("Has a port", "Has no port"), is_overseas: yes("Is overseas", "Isn't overseas"), has_owner_religion: yes("Follows its owner's religion", "Doesn't follow its owner's religion"),
  has_owner_culture: yes("Shares its owner's culture", "Doesn't share its owner's culture"), is_in_capital_area: yes("Is connected to the capital by land", "Isn't connected to the capital by land"), is_bankrupt: yes("Is bankrupt", "Isn't bankrupt"),
  is_reformation_center: yes("Is a centre of reformation", "Isn't a centre of reformation"), ai: yes("Is played by the computer", "Is played by a person"), always: yes("Always", "Never on its own: something else has to set it off"),
  primitives: yes("Is a primitive nation", "Isn't a primitive nation"), uses_devotion: yes("Uses devotion", "Doesn't use devotion"), is_owned_by_trade_company: yes("Belongs to a trade company", "Doesn't belong to a trade company"),
  has_seat_in_parliament: yes("Has a seat in parliament", "Has no seat in parliament"), has_states_general_mechanic: yes("Has the States General", "Doesn't have the States General"),
  stability: least("Stability"), num_of_cities: (a, no) => [no ? `Has fewer than ${a} provinces` : `Has at least ${a} provinces`], adm: least("The ruler's administrative skill"), dip: least("The ruler's diplomatic skill"), mil: least("The ruler's military skill"),
  ADM: least("The ruler's administrative skill"), DIP: least("The ruler's diplomatic skill"), MIL: least("The ruler's military skill"), adm_tech: least("Administrative technology"), dip_tech: least("Diplomatic technology"), mil_tech: least("Military technology"),
  num_of_loans: (a, no) => [no ? `Has fewer than ${a} loans` : `Has at least ${a} loans`], num_of_ports: (a, no) => [no ? `Has fewer than ${a} ports` : `Has at least ${a} ports`], num_of_subjects: (a, no) => [no ? `Has fewer than ${a} subjects` : `Has at least ${a} subjects`],
  heir_age: least("The heir's age"), ruler_age: least("The ruler's age"), years_of_income: least("Treasury, in years of income,"), manpower_percentage: (a, no) => [`Manpower is ${no ? "below" : "at least"} ${Math.round(a * 100)}% of the maximum`],
  total_development: least("Total development"), development: least("Development"), base_tax: least("Base tax"), local_autonomy: least("Local autonomy", "%"), liberty_desire: least("Liberty desire", "%"),
};
// numbers in these triggers name a thing rather than setting a minimum
const NAMED = new Set(["owns", "owns_core_province", "province_id", "advisor_exists"]);
// scripts write a skill of 950 and the like for monarch points
const POINTS = { adm: "administrative", dip: "diplomatic", mil: "military", adm_power: "administrative", dip_power: "diplomatic", mil_power: "military" };

const SCOPES = {
  owner: "Its owner", controller: "Its controller", capital_scope: "Its capital", overlord: "Its overlord", emperor: "The Holy Roman Emperor", colonial_parent: "The country that rules this colony",
  FROM: "The country behind it", ROOT: "This country", PREV: "The one above", "event_target:EmperorOfChina": "The Emperor of China",
};
const PLACES = { province: "province", country: "country", active_trade_node: "trade node it trades in", hired_mercenary_company: "hired mercenary company" };
function scopeName(n) {
  const k = n.scope || n.key || "";
  if (n.scopeName) return n.scopeName;
  if (SCOPES[k]) return SCOPES[k];
  const m = k.match(/^(any|all)_(.+)$/);
  if (m) {
    const thing = m[2].replace(/^owned_province$/, "province it owns").replace(/^core_province$/, "province it has a core on").replace(/^neighbor_/, "neighbouring ").replace(/^subject_country$/, "subject").replace(/^rival_country$/, "rival")
      .replace(/^enemy_country$/, "enemy").replace(/^known_country$/, "country it knows of").replace(/^ally$/, "ally");
    return `${m[1] === "any" ? "At least one" : "Every"} ${PLACES[thing] || thing.replace(/_/g, " ")}`;
  }
  return humanise(k.replace(/^event_target:/, ""));
}

function argument(n) {
  const a = n.argument;
  if (a !== undefined && WHO[a]) return WHO[a];
  if (n.ref && n.refName) return h("a", { href: hrefFor(n.ref) }, n.refName);
  if (a === "true") return "yes";
  if (a === "false") return "no";
  if (a === undefined) return "";
  return /^-?[\d.]+$/.test(a) || /[A-Z ]/.test(a) ? a.replace(/_/g, " ") : inline(humanise(a));
}

function sentenceFor(n, no) {
  const a = argument(n);
  if (n.comparison === "parameters") return [`${no ? "Not: " : ""}${humanise(n.key)}`, h("small", {}, (n.script || "").replace(/_/g, " "))];
  if (POINTS[n.key.toLowerCase()] && Number(n.argument) > 6) return [`Has ${no ? "fewer than" : "at least"} ${n.argument} ${POINTS[n.key.toLowerCase()]} points`];
  const phrase = PHRASES[n.key];
  if (phrase) return phrase(a, no);
  const name = humanise(n.key).replace(/ trigger$/, "");
  if (n.comparison === "atLeast" && !NAMED.has(n.key)) return [`${name}: ${no ? "below" : "at least"} ${a}`];
  if (a === "yes" || a === "no") return [`${name}: ${(a === "yes") !== no ? "yes" : "no"}`];
  return [`${name}: ${no ? "not " : ""}`, a];
}

// ------------------------------------------------------------------ drawing
const list = (title, children) => h("div.logic", {}, h("p", {}, title), h("ul", {}, children.map((c) => h("li", {}, c))));
const isLogic = (n) => ["And", "Or", "Not", "Nor", "Nand", "AtLeastN"].includes(n.type);

export function renderCondition(n, no = false) {
  const kids = n.children;
  // one condition inside "all of these" or "any of these" doesn't need the heading
  if ((n.type === "And" || n.type === "Or") && kids.length === 1) return renderCondition(kids[0], no);
  if (n.type === "Not" || n.type === "Nor") {
    if (kids.length === 1 && !no && !isLogic(kids[0]) && kids[0].type !== "ScopeChange") return renderCondition(kids[0], true);
    return list(no ? "At least one of these:" : "None of these:", kids.map((k) => renderCondition(k)));
  }
  if (n.type === "And") return list(no ? "Not all of these:" : "All of these:", kids.map((k) => renderCondition(k)));
  if (n.type === "Or") return list(no ? "None of these:" : "At least one of these:", kids.map((k) => renderCondition(k)));
  if (n.type === "AtLeastN") return list(`${no ? "Fewer than" : "At least"} ${n.amount} of these:`, kids.map((k) => renderCondition(k)));
  if (n.type === "ScopeChange") return list(`${no ? "Not true: " : ""}${scopeName(n)}:`, kids.map((k) => renderCondition(k)));
  return h("span.term", {}, sentenceFor(n, no));
}

export const countryNamed = (trees) => {
  // the one country a condition is about, when it names one outright (tag = FRA at the top level)
  const top = trees.flatMap((t) => (t.type === "And" ? t.children : [t]));
  const tags = top.filter((n) => n.key === "tag" && n.ref?.startsWith(`${ID}country/`));
  return tags.length === 1 ? { iri: tags[0].ref, name: tags[0].refName } : null;
};
