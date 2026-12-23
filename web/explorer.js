import init, * as oxigraph from "./vendor/oxigraph/web.js";
import cytoscape from "./vendor/cytoscape.esm.min.mjs";
import cola from "./vendor/cytoscape-cola.esm.min.mjs";
import { ONT, ID, GRAPH, SITE, PREFIXES, sparql, describeDataset, graphsFor } from "./sparql.js";
import { siteHeader, mute, niceDate } from "./site.js";

cytoscape.use(cola);

const RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type";
const RDFS_LABEL = "http://www.w3.org/2000/01/rdf-schema#label";

const TYPE_COLOURS = {
  Country: "#5b78bd",
  Province: "#8fa0a8",
  Area: "#b9ad97",
  Region: "#a3926f",
  SuperRegion: "#8b7a58",
  TradeNode: "#5aa39d",
  ModifierKey: "#d3a640",
  IdeaGroup: "#4f9a76",
  Idea: "#7dbf9e",
  Policy: "#bb6789",
  Technology: "#4a98a6",
  GovernmentReform: "#7d8dc4",
  EventModifier: "#c96f56",
  StaticModifier: "#a35a45",
  EstatePrivilege: "#a083cf",
  ModifierSource: "#d2879a",
  Religion: "#cdb255",
  Culture: "#a2bb74",
  Event: "#8a94a3",
  EventOption: "#a3abb7",
  Decision: "#6d8db0",
  Mission: "#a07f5c",
  ScriptedEffect: "#a6acae",
  DerivedValue: "#9479c9",
  Define: "#a0a158",
  WikiFormula: "#7aa755",
};
const TYPE_LABELS = {
  ModifierKey: "Modifier key",
  IdeaGroup: "Idea group",
  GovernmentReform: "Government reform",
  EventModifier: "Event modifier",
  StaticModifier: "Static modifier",
  EstatePrivilege: "Estate privilege",
  ModifierSource: "Other modifier source",
  SuperRegion: "Super-region",
  TradeNode: "Trade node",
  EventOption: "Event option",
  ScriptedEffect: "Scripted effect",
  DerivedValue: "Derived value",
  WikiFormula: "Wiki formula",
  CasusBelli: "Casus belli",
  WarGoal: "War goal",
  PeaceTreaty: "Peace treaty",
};
// classes that only say "this is some kind of X"; a more specific type wins when present
const GENERIC_TYPES = new Set(["ModifierSource", "ScriptObject"]);

const $ = (id) => document.getElementById(id);
const local = (iri) => iri.replace(ONT, "").replace(ID, "");
const typeName = (t) => TYPE_LABELS[t] || t;

let store;
let cy;
const meta = new Map(); // iri -> {label, type, colour}
let searchIndex = [];
let selected = null;

// ------------------------------------------------------------------ queries
// Two backends with the same interface:
//  - local: the files are loaded into Oxigraph running in the page (WASM); queries see what has been loaded
//  - remote: a SPARQL endpoint holding the whole dataset (config.json {"endpoint": ...}, or ?endpoint=...)
// Both return a boolean (ASK), an array of Map(var -> term) (SELECT), or an array of quads (CONSTRUCT),
// with terms shaped like Oxigraph's: {termType, value, datatype: {value}, language}.
let remote = null; // {endpoint, graphs: [all graph IRIs], triples}
const ROW_LIMIT = 5000;

async function q(text) {
  return remote ? remoteQuery(PREFIXES + text) : store.query(PREFIXES + text, { use_default_graph_as_union: true });
}

const remoteQuery = (text) => sparql(remote.endpoint, text, graphsFor(remote.graphs, currentSnapshot), remote.graphs);

function formatValue(term) {
  if (!term) return "";
  if (term.termType !== "Literal") return local(term.value);
  const dt = term.datatype?.value || "";
  if (dt.endsWith("#boolean")) return term.value === "true" ? "yes" : "no";
  if (dt.endsWith("#decimal") || dt.endsWith("#integer") || dt.endsWith("#double")) {
    const n = Number(term.value);
    return n > 0 && !dt.endsWith("#integer") ? `+${term.value}` : term.value;
  }
  return term.value;
}

async function hydrate(iris) {
  const missing = [...new Set(iris)].filter((i) => !meta.has(i));
  for (let i = 0; i < missing.length; i += 400) {
    const values = missing.slice(i, i + 400).map((x) => `<${x}>`).join(" ");
    const rows = await q(`SELECT ?s ?label ?key ?arg ?scope ?role ?type ?colour ?src WHERE {
      VALUES ?s { ${values} }
      OPTIONAL { ?s rdfs:label ?label }
      OPTIONAL { ?s ont:key ?key }
      OPTIONAL { ?s ont:argument ?arg }
      OPTIONAL { ?s ont:scopeKey ?scope }
      OPTIONAL { ?s ont:role ?role }
      OPTIONAL { ?s a ?type FILTER(STRSTARTS(STR(?type), STR(ont:))) }
      OPTIONAL { ?s ont:colour ?colour }
      OPTIONAL { ?s a ont:ModifierSource BIND(true AS ?src) }
    }`);
    for (const r of rows) {
      const s = r.get("s").value;
      const m = meta.get(s) || {};
      m.label = m.label || r.get("label")?.value;
      m.key = m.key || r.get("key")?.value;
      m.arg = m.arg || r.get("arg")?.value;
      m.scope = m.scope || r.get("scope")?.value;
      m.role = m.role || r.get("role")?.value;
      const t = r.get("type") ? local(r.get("type").value) : undefined;
      if (t && (!m.type || (GENERIC_TYPES.has(m.type) && !GENERIC_TYPES.has(t)))) m.type = t;
      m.colour = m.colour || r.get("colour")?.value;
      m.isSource = m.isSource || !!r.get("src");
      meta.set(s, m);
    }
    for (const s of missing.slice(i, i + 400)) {
      if (!meta.has(s)) meta.set(s, {});
    }
  }
}

// unlabelled things (condition-tree nodes, grants) fall back to their script key, then their class
const UNLABELLED_BY_TYPE = new Set(["And", "Or", "Not", "Nor", "Nand", "AtLeastN", "ScopeChange", "ModifierGrant",
  "ModifierBlock", "ScriptedGrant", "EventTrigger", "ValueEffect", "Condition"]);
const labelOf = (iri) => {
  const m = meta.get(iri) || {};
  if (m.label) return m.label;
  if (m.type === "TriggerCall" && m.key) return m.arg !== undefined ? `${m.key} = ${m.arg}` : m.key;
  if (m.type === "ScopeChange" && m.scope) return `${m.scope} = { … }`;
  if (m.type === "Condition" && m.role) return `${m.role} (condition)`;
  if (m.key) return m.key;
  if (UNLABELLED_BY_TYPE.has(m.type)) return typeName(m.type);
  return local(iri).split("/").pop();
};

// ------------------------------------------------------------------ graph
// Cytoscape sizes its canvas in whole CSS pixels. At any browser zoom but 100%, those don't line up with the screen's
// own pixels, so the browser stretches the drawing by a fraction of a pixel and smears it. Here the canvas covers an
// exact number of screen pixels, starting on one.
function matchScreenPixels() {
  const renderer = cy.renderer();
  const original = renderer.matchCanvasSize;
  let box = null;
  let ratio = 0;
  renderer.getPixelRatio = () => window.devicePixelRatio || 1;
  renderer.matchCanvasSize = (container) => {
    const now = renderer.findContainerClientCoords(); // a new array each time the graph's place or size changes
    if (now === box && ratio === renderer.getPixelRatio()) return;
    box = now;
    ratio = renderer.getPixelRatio();
    renderer.canvasWidth = null; // or the original may decide there's nothing to do
    original.call(renderer, container);
    const { left, top, right, bottom } = container.getBoundingClientRect();
    const [x, y] = [Math.round(left * ratio), Math.round(top * ratio)];
    const [w, h] = [Math.floor(right * ratio + 0.05) - x, Math.floor(bottom * ratio) - y];
    const { canvasContainer, canvases, bufferCanvases } = renderer.data;
    Object.assign(canvasContainer.style, { left: `${x / ratio - left}px`, top: `${y / ratio - top}px` });
    for (const c of [canvasContainer, ...canvases, ...bufferCanvases]) Object.assign(c.style, { width: `${w / ratio}px`, height: `${h / ratio}px` });
    for (const c of canvases) Object.assign(c, { width: w, height: h });
    renderer.canvasWidth = w;
    renderer.canvasHeight = h;
  };
}

// Cytoscape draws each label once at a round-numbered size, then shrinks that picture to fit the zoom, which blurs it.
// Drawing straight to the screen keeps text sharp, but takes longer, so a big graph uses the pictures while it's moving.
const QUICK_WHEN_MOVING = 150; // nodes
function drawSharply() {
  const renderer = cy.renderer();
  const pictures = { layered: renderer.drawLayeredElements, cached: renderer.drawCachedElements };
  let moving = false;
  let rest = null;
  const draw = (kind) => function (context, elements, ratio, extent) {
    if (moving) return pictures[kind].call(renderer, context, elements, ratio, extent);
    for (const e of elements) {
      const b = e.boundingBox();
      if (!extent || (b.x1 <= extent.x2 && b.x2 >= extent.x1 && b.y1 <= extent.y2 && b.y2 >= extent.y1)) renderer.drawElement(context, e);
    }
  };
  renderer.drawLayeredElements = draw("layered");
  renderer.drawCachedElements = draw("cached");
  cy.on("viewport position", () => {
    if (cy.nodes().length <= QUICK_WHEN_MOVING) return;
    moving = true;
    clearTimeout(rest);
    rest = setTimeout(() => {
      moving = false;
      cy.forceRender();
    }, 140);
  });
}

function setupGraph() {
  cy = cytoscape({
    container: $("graph"),
    motionBlur: false,
    style: [
      {
        selector: "node",
        style: {
          label: "data(short)",
          "font-size": 13,
          "font-family": "Barlow, sans-serif",
          "font-weight": 500,
          "text-valign": "bottom",
          "text-margin-y": 3,
          "text-wrap": "wrap",
          "text-max-width": 130,
          "min-zoomed-font-size": 5,
          color: "#eef2ec",
          "text-outline-color": "#13222c",
          "text-outline-width": 2,
          width: 18,
          height: 18,
          "background-color": "data(colour)",
          "border-width": 1,
          "border-color": "#13222c",
        },
      },
      { selector: 'node[type = "ModifierKey"]', style: { shape: "diamond", width: 22, height: 22 } },
      { selector: 'node[type = "DerivedValue"]', style: { shape: "hexagon", width: 28, height: 28, "font-weight": "bold" } },
      { selector: 'node[type = "Country"]', style: { shape: "round-rectangle", width: 26, height: 20, "border-color": "#eef2ec" } },
      { selector: 'node[type = "Province"]', style: { width: 12, height: 12 } },
      { selector: "node:selected", style: { "border-width": 3, "border-color": "#d8c491" } },
      // full names, always readable, for the hovered or selected node
      {
        selector: "node.hover, node:selected",
        style: { label: "data(label)", "min-zoomed-font-size": 0, "z-index": 10, color: "#1d1a10", "text-outline-width": 0, "text-background-color": "#f4f1e6", "text-background-opacity": 0.95, "text-background-padding": 2 },
      },
      // condition trees read left to right
      { selector: "node.tree", style: { "text-valign": "center", "text-halign": "right", "text-margin-x": 5, "text-margin-y": 0, "text-max-width": 220 } },
      { selector: "node.faded", style: { opacity: 0.25 } },
      {
        selector: "edge",
        style: {
          width: 1.2,
          "line-color": "#4c6b7a",
          "target-arrow-color": "#4c6b7a",
          "target-arrow-shape": "triangle",
          "arrow-scale": 0.7,
          "curve-style": "bezier",
          // edge names only on hover or next to the selection; modifier values always
          label: "",
          "font-size": 9,
          "font-family": "Barlow, sans-serif",
          color: "#b9c9cd",
          "text-rotation": "autorotate",
          "text-background-color": "#13222c",
          "text-background-opacity": 1,
          "text-background-padding": 1,
        },
      },
      { selector: "edge.grant", style: { "line-color": "#8f7a45", "target-arrow-color": "#8f7a45", color: "#e8d8ae", label: "data(label)" } },
      { selector: "edge.hover, edge.near", style: { label: "data(label)", "z-index": 9, width: 2 } },
      { selector: "edge.faded", style: { opacity: 0.15 } },
    ],
  });
  matchScreenPixels();
  drawSharply();
  window.explorer = { cy };

  cy.on("tap", "node", (e) => select(e.target.id()).catch(showError));
  cy.on("dbltap", "node", (e) => expand(e.target.id()));
  // hovering a node names it and its edges and fades everything unconnected. It waits until the
  // pointer rests on a node, so sweeping across a big graph doesn't restyle it dozens of times,
  // and big graphs skip the fading, which restyles every element.
  let hoverTimer = null;
  let hovered = null;
  const clearHover = () => {
    clearTimeout(hoverTimer);
    if (!hovered) return;
    cy.batch(() => {
      hovered.removeClass("hover");
      cy.$(".faded").removeClass("faded");
    });
    hovered = null;
  };
  cy.on("mouseover", "node", (e) => {
    clearHover();
    hoverTimer = setTimeout(() => {
      const n = e.target;
      hovered = n.union(n.connectedEdges());
      cy.batch(() => {
        hovered.addClass("hover");
        const total = cy.elements().length;
        if (total > 40 && total <= 600) cy.elements().not(n.closedNeighborhood()).addClass("faded");
      });
    }, 90);
  });
  cy.on("mouseout", "node", clearHover);
  cy.on("mouseover", "edge", (e) => e.target.addClass("hover"));
  cy.on("mouseout", "edge", (e) => e.target.removeClass("hover"));
  $("fit").onclick = () => cy.fit(undefined, 30);
  $("relayout").onclick = () => layout();
  $("clear").onclick = () => {
    stopLayout();
    cy.elements().remove();
    updateLegend();
  };
  $("physics").onclick = () => {
    physicsOn = !physicsOn;
    updatePhysicsButton();
    if (physicsOn) startPhysics(2000);
    else stopLayout();
  };
  updatePhysicsButton();
  // with physics on, the simulation runs while a node is dragged and stops shortly after
  cy.on("grab", "node", (e) => {
    if (!physicsOn) return;
    if (cy.nodes().length > SIMULATION_MAX_NODES) startPull(e.target);
    else startPhysics();
  });
  cy.on("free", "node", () => {
    if (pulling) pulling.released = true;
    if (!physicsOn || !running) return;
    clearTimeout(physicsTimer);
    physicsTimer = setTimeout(stopLayout, 1500);
  });
}

// only the types on screen, so the legend stays small
function updateLegend() {
  const present = new Set(cy.nodes().map((n) => n.data("type")).filter(Boolean));
  const entries = Object.entries(TYPE_COLOURS).filter(([t]) => present.has(t));
  $("legend").innerHTML = entries.map(([t, c]) => `<span style="--c:${c}">${typeName(t)}</span>`).join("");
  $("legend").hidden = entries.length === 0;
}

// Layout is computed on the server (Graphviz, via the layout service named in config.json) so the
// browser only draws. Without a service, the browser lays out with a bounded number of iterations.
// Physics (cola) is off by default. When it's on, it runs while you drag a node (and for a moment
// after), so neighbours follow, then sleeps: an idle graph costs nothing.
let physicsOn = false;
let physicsTimer = null;
let running = null;
let layoutService = null;
let layoutSeq = 0;
// Up to this many nodes, physics is a real simulation. Bigger graphs use pull() instead: a
// simulation either squeezes a spaced-out graph together or blows it apart, and is slow.
const SIMULATION_MAX_NODES = 150;
const TREE_EDGES = new Set(["operand", "root", "condition", "argumentRef"]);

// A tidy left-to-right tree: leaves take one row each, in order, and every parent sits
// level with the middle of its children, so no edges cross. Used when there is no layout service.
function treePositions(roots) {
  const pos = new Map();
  let row = 0;
  const visit = (node, depth) => {
    if (pos.has(node.id())) return pos.get(node.id()).y;
    pos.set(node.id(), { x: depth * 230, y: 0 }); // reserve, in case of cycles
    const kids = node.outgoers("node").filter((k) => !pos.has(k.id()));
    let y;
    if (kids.length === 0) y = row++ * 28;
    else {
      const ys = kids.map((k) => visit(k, depth + 1));
      y = (Math.min(...ys) + Math.max(...ys)) / 2;
    }
    pos.get(node.id()).y = y;
    return y;
  };
  roots.forEach((r) => visit(r, 0));
  cy.nodes().forEach((n) => {
    if (!pos.has(n.id())) visit(n, 0);
  });
  return pos;
}

function stopLayout() {
  clearTimeout(physicsTimer);
  pulling = null;
  if (running) running.stop();
  running = null;
}

function fitView() {
  cy.fit(undefined, 30);
  if (cy.zoom() > 1.4) {
    cy.zoom(1.4);
    cy.center();
  }
}

async function serverLayout(mode, nodes, edges, pinned) {
  // Every node gets room for its label, whatever the size of the graph: a big one starts zoomed
  // far out, and its text is readable, without overlaps, once you zoom in.
  const body = {
    mode,
    nodes: nodes.map((n) => {
      const bb = n.boundingBox({ includeLabels: true, includeOverlays: false });
      const entry = { id: n.id(), w: Math.round(bb.w), h: Math.round(bb.h) };
      if (mode !== "tree") {
        // Graphviz centres the box on the node, but the label hangs below it: reserve a box that
        // covers the label from the node's centre
        const { x, y } = n.position();
        entry.w = Math.round(2 * Math.max(bb.x2 - x, x - bb.x1));
        entry.h = Math.round(2 * Math.max(bb.y2 - y, y - bb.y1));
      }
      if (pinned.has(n.id())) Object.assign(entry, { x: n.position("x"), y: n.position("y"), pin: true });
      return entry;
    }),
    edges: edges.map((e) => [e.data("source"), e.data("target")]),
  };
  const r = await fetch(layoutService, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`layout service: HTTP ${r.status}`);
  return (await r.json()).positions;
}

// pinned: ids of nodes already placed, which keep their positions (used when adding to the graph)
async function layout({ keepView = false, pinned = new Set() } = {}) {
  stopLayout();
  const seq = ++layoutSeq;
  const nodes = cy.nodes();
  const edges = cy.edges();
  if (!nodes.length) return;
  const isTree = edges.length > 0 && edges.every((e) => TREE_EDGES.has(e.data("label")));
  nodes.toggleClass("tree", isTree);
  let pos = null;
  if (layoutService) {
    try {
      pos = await serverLayout(isTree ? "tree" : "force", nodes, edges, isTree ? new Set() : pinned);
    } catch (e) {
      console.warn("layout service unavailable; laying out in the browser", e);
    }
  }
  if (seq !== layoutSeq) return; // a newer layout has started
  if (pos) {
    cy.batch(() => nodes.forEach((n) => pos[n.id()] && n.position({ x: pos[n.id()][0], y: pos[n.id()][1] })));
  } else if (isTree) {
    const tree = treePositions(nodes.filter((x) => x.indegree(false) === 0));
    cy.batch(() => nodes.forEach((n) => n.position(tree.get(n.id()))));
  } else {
    const n = nodes.length;
    cy.layout({
      name: "cose",
      animate: false,
      nodeDimensionsIncludeLabels: true,
      nodeRepulsion: () => (n > 150 ? 15000 : 40000),
      idealEdgeLength: () => (n > 150 ? 50 : 70),
      nodeOverlap: 30,
      componentSpacing: 80,
      gravity: 0.3,
      numIter: Math.max(150, Math.round(1500 - n * 2.5)),
      randomize: pinned.size === 0,
    }).run();
  }
  if (!keepView) fitView();
  updatePhysicsButton();
  if (physicsOn) startPhysics(2000);
}

// settleMs: stop after this long (used after a layout); without it, run until the drag ends
function startPhysics(settleMs) {
  clearTimeout(physicsTimer);
  const n = cy.nodes().length;
  if (n === 0 || n > SIMULATION_MAX_NODES) return;
  if (!running) {
    running = cy.layout({
      name: "cola",
      animate: true,
      infinite: true,
      fit: false,
      randomize: false,
      avoidOverlap: true,
      nodeDimensionsIncludeLabels: true,
      handleDisconnected: false,
      nodeSpacing: () => 10,
      edgeLength: () => 80,
    });
    running.run();
  }
  if (settleMs) physicsTimer = setTimeout(stopLayout, settleMs);
}

// Physics for big graphs: connected nodes trail after a dragged one, more loosely the more
// connections they have, so a leaf comes along and a hub stays put. Everything else keeps its place.
let pulling = null;

function startPull(node) {
  stopLayout();
  const follow = new Map([[node.id(), 1]]);
  const queue = [node];
  while (queue.length) {
    const from = queue.shift();
    from.neighborhood("node").forEach((n) => {
      if (follow.has(n.id())) return;
      const f = follow.get(from.id()) / n.neighborhood("node").length;
      follow.set(n.id(), f);
      if (f > 0.02) queue.push(n);
    });
  }
  follow.delete(node.id());
  const start = { ...node.position() };
  const followers = [...follow].filter(([, f]) => f > 0.02).map(([id, f]) => {
    const n = cy.getElementById(id);
    return { n, f, x: n.position("x"), y: n.position("y"), dx: 0, dy: 0 };
  });
  const state = { released: false };
  pulling = state;
  const step = () => {
    if (pulling !== state) return;
    const ddx = node.position("x") - start.x;
    const ddy = node.position("y") - start.y;
    let left = 0;
    cy.batch(() => {
      for (const o of followers) {
        const mx = (ddx * o.f - o.dx) * 0.2;
        const my = (ddy * o.f - o.dy) * 0.2;
        if (Math.abs(mx) + Math.abs(my) < 0.1) continue;
        o.dx += mx;
        o.dy += my;
        o.n.position({ x: o.x + o.dx, y: o.y + o.dy });
        left++;
      }
    });
    if (state.released && !left) pulling = null;
    else requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function updatePhysicsButton() {
  const b = $("physics");
  b.textContent = physicsOn ? "Physics: on" : "Physics: off";
  b.title = "When on, dragging a node pulls its neighbours along";
}

async function addEdges(edges, { append }) {
  const iris = edges.flatMap((e) => [e.from, e.to]);
  await hydrate(iris);
  if (!append) {
    stopLayout();
    cy.elements().remove();
  }
  const els = [];
  for (const iri of new Set(iris)) {
    if (cy.getElementById(iri).nonempty()) continue;
    const m = meta.get(iri) || {};
    els.push({
      group: "nodes",
      data: {
        id: iri,
        label: labelOf(iri),
        short: shorten(labelOf(iri)),
        type: m.type || "",
        colour: (m.type === "Country" && m.colour && mute(m.colour)) || TYPE_COLOURS[m.type] || (m.isSource ? TYPE_COLOURS.ModifierSource : "#a9b4b8"),
      },
    });
  }
  for (const e of edges) {
    const id = `${e.from}|${e.label}|${e.to}`;
    if (cy.getElementById(id).nonempty()) continue;
    els.push({ group: "edges", data: { id, source: e.from, target: e.to, label: e.label }, classes: e.grant ? "grant" : "" });
  }
  const added = cy.add(els);
  // new nodes start next to an existing neighbour, so appending doesn't scramble the picture
  if (append) {
    for (const node of added.nodes()) {
      const anchor = node.neighborhood("node").filter((x) => !added.contains(x))[0];
      if (anchor) node.position({ x: anchor.position("x") + (Math.random() - 0.5) * 80, y: anchor.position("y") + (Math.random() - 0.5) * 80 });
    }
  }
  updateLegend();
  const previous = cy.nodes().not(added.nodes());
  await layout({ keepView: append && previous.length > 0, pinned: append ? new Set(previous.map((n) => n.id())) : new Set() });
}

// long names are cut at a word boundary on the canvas; hover or select shows the whole name
function shorten(text, max = 34) {
  if (!text || text.length <= max) return text;
  const cut = text.slice(0, max);
  return `${cut.slice(0, Math.max(cut.lastIndexOf(" "), max - 10)).trimEnd()}…`;
}

function rowsToEdges(rows) {
  const edges = [];
  for (const r of rows) {
    const from = r.get("from");
    const to = r.get("to");
    if (!from || !to || from.termType !== "NamedNode" || to.termType !== "NamedNode") continue;
    const edge = r.get("edge");
    const isGrant = edge && edge.termType === "Literal";
    edges.push({ from: from.value, to: to.value, label: edge ? formatValue(edge) : "", grant: isGrant });
  }
  return edges;
}

function quadsToEdges(quads) {
  return quads
    .filter((x) => x.object.termType === "NamedNode" && x.predicate.value !== RDF_TYPE)
    .map((x) => ({ from: x.subject.value, to: x.object.value, label: local(x.predicate.value) }));
}

// The neighbourhood of a node, with modifier grants collapsed into
// source -[value]-> modifier key edges.
function neighbourhoodQuery(iri) {
  return `SELECT ?from ?edge ?to WHERE {
  {
    BIND(<${iri}> AS ?from)
    <${iri}> ont:grants ?g . ?g ont:modifier ?to ; ont:value ?edge .
  } UNION {
    BIND(<${iri}> AS ?to)
    ?from ont:grants ?g . ?g ont:modifier <${iri}> ; ont:value ?edge .
  } UNION {
    BIND(<${iri}> AS ?from)
    <${iri}> ?edge ?to .
    FILTER(isIRI(?to) && ?edge NOT IN (rdf:type, ont:grants, ont:affects))
  } UNION {
    BIND(<${iri}> AS ?to)
    ?from ?edge <${iri}> .
    FILTER(?edge NOT IN (rdf:type, ont:grants, ont:affects, ont:modifier))
  }
} LIMIT 250`;
}

async function expand(iri) {
  await run(neighbourhoodQuery(iri), { append: true, quiet: true });
  await select(iri);
}

// ------------------------------------------------------------------ selection
async function select(iri) {
  selected = iri;
  await hydrate([iri]);
  const m = meta.get(iri) || {};
  $("selected").hidden = false;
  $("selected-title").textContent = labelOf(iri);
  $("selected-type").textContent = `${typeName(m.type || "Resource")} · ${local(iri)}`;

  const actions = $("selected-actions");
  actions.innerHTML = "";
  const btn = (text, fn) => {
    const b = document.createElement("button");
    b.textContent = text;
    b.onclick = fn;
    actions.append(b);
  };
  btn("Expand", () => expand(iri).catch(showError));
  btn("Show alone", () => run(neighbourhoodQuery(iri), { append: false, quiet: true }));
  for (const c of CANNED.filter((c) => c.needs && [].concat(c.needs).some((n) => n === m.type || n === "*"))) btn(c.short, () => runCanned(c, iri));

  const rows = await q(`SELECT ?p ?o WHERE { <${iri}> ?p ?o FILTER(?p != rdf:type) } ORDER BY ?p LIMIT 200`);
  await hydrate(rows.filter((r) => r.get("o").termType === "NamedNode").map((r) => r.get("o").value));
  const tbody = $("selected-props");
  tbody.innerHTML = "";
  for (const r of rows) {
    const p = r.get("p").value;
    const o = r.get("o");
    if (p === RDFS_LABEL) continue;
    const tr = tbody.insertRow();
    tr.insertCell().textContent = p.startsWith(ONT) ? local(p) : p.split(/[#/]/).pop();
    const cell = tr.insertCell();
    if (o.termType === "NamedNode") cell.append(iriLink(o.value));
    else cell.textContent = formatValue(o);
  }
  if (cy.getElementById(iri).nonempty()) {
    cy.$(":selected").unselect();
    cy.edges().removeClass("near");
    cy.getElementById(iri).select();
    cy.getElementById(iri).connectedEdges().addClass("near");
  }
}

function iriLink(iri) {
  const a = document.createElement("a");
  a.className = "iri";
  a.textContent = labelOf(iri);
  a.title = iri;
  a.onclick = () => {
    if (cy.getElementById(iri).empty()) expand(iri).catch(showError);
    else select(iri).catch(showError);
  };
  return a;
}

// ------------------------------------------------------------------ canned questions
const DEFAULTS = {
  ModifierKey: ID + "modifier/global_tax_modifier",
  Country: ID + "country/FRA",
  EventModifier: ID + "event_modifier/thriving_arms_industry",
  DerivedValue: ID + "value/provincial_tax_income",
  Event: ID + "event/flavor_fra.115",
  Decision: ID + "decision/british_nation",
};

const CANNED = [
  {
    id: "neighbours",
    title: "Country: neighbours and ideas",
    short: "Neighbours & ideas",
    desc: "Bordering countries on the snapshot date, national ideas, and the modifiers they grant",
    needs: "Country",
    query: (x) => `SELECT ?from ?edge ?to WHERE {
  { BIND(<${x}> AS ?from) <${x}> ont:bordersCountry ?to . BIND(ont:bordersCountry AS ?edge) }
  UNION { ?grp a ont:IdeaGroup ; ont:national true ; ont:condition/ont:references <${x}> .
          BIND(?grp AS ?from) BIND(<${x}> AS ?to) BIND(ont:condition AS ?edge) }
  UNION { ?grp a ont:IdeaGroup ; ont:national true ; ont:condition/ont:references <${x}> .
          ?from ont:partOf ?grp . BIND(?grp AS ?to) BIND(ont:partOf AS ?edge) }
  UNION { ?grp a ont:IdeaGroup ; ont:national true ; ont:condition/ont:references <${x}> .
          ?from ont:partOf ?grp ; ont:grants ?g . ?g ont:modifier ?to ; ont:value ?edge . }
}`,
  },
  {
    id: "grants",
    title: "What grants a modifier?",
    short: "What grants this?",
    desc: "Every definition granting the selected modifier key, with values",
    needs: "ModifierKey",
    query: (x) => `SELECT ?from ?edge ?to WHERE {
  ?from ont:grants ?g . ?g ont:modifier <${x}> ; ont:value ?edge .
  BIND(<${x}> AS ?to)
} LIMIT 400`,
  },
  {
    id: "ranked",
    title: "Modifier sources ranked",
    short: "Rank sources",
    desc: "Table of the selected modifier key's sources, largest value first, with the kind of source",
    needs: "ModifierKey",
    query: (x) => `SELECT ?source ?kind ?value WHERE {
  ?source ont:grants ?g ; ont:sourceKind ?kind . ?g ont:modifier <${x}> ; ont:value ?value .
  FILTER(isNumeric(?value))
} ORDER BY DESC(?value) LIMIT 300`,
  },
  {
    id: "applies",
    title: "What applies a named modifier?",
    short: "What applies this?",
    desc: "Events, decisions, missions, and other script that add the selected event modifier",
    needs: "EventModifier",
    query: (x) => `SELECT ?from ?edge ?to WHERE {
  { ?sg ont:appliesModifier <${x}> ; ont:grantedBy ?from ; ont:effect ?e .
    OPTIONAL { ?sg ont:duration ?d }
    BIND(<${x}> AS ?to) BIND(IF(BOUND(?d), CONCAT(?e, " ", STR(?d), "d"), ?e) AS ?edge) }
  UNION { ?sg ont:appliesModifier <${x}> ; ont:grantedBy ?opt . ?opt ont:partOf ?from0 .
          BIND(?opt AS ?from) BIND(?from0 AS ?to) BIND(ont:partOf AS ?edge) }
} LIMIT 300`,
  },
  {
    id: "mentions",
    title: "Conditions that mention the selection",
    short: "Mentioned in conditions",
    desc: "Modifier sources whose conditions reference the selected entity (e.g. a religion, idea group, or country)",
    needs: "*",
    query: (x) => `SELECT ?source ?kind ?role ?negated WHERE {
  { ?c ont:references <${x}> BIND(false AS ?negated) } UNION { ?c ont:referencesNegated <${x}> BIND(true AS ?negated) }
  ?c ont:role ?role .
  { ?source ont:condition ?c } UNION { ?blk ont:condition ?c ; ont:inSource ?source }
  OPTIONAL { ?source ont:sourceKind ?kind }
} LIMIT 500`,
  },
  {
    id: "totals",
    title: "Country: national idea totals",
    short: "Idea totals",
    desc: "Sum of each modifier across the selected country's national ideas",
    needs: "Country",
    query: (x) => `SELECT ?modifier (SUM(?v) AS ?total) (COUNT(?g) AS ?grants) WHERE {
  ?grp a ont:IdeaGroup ; ont:national true ; ont:condition/ont:references <${x}> .
  ?idea ont:partOf ?grp ; ont:grants ?g .
  ?g ont:modifier ?modifier ; ont:value ?v .
  FILTER(isNumeric(?v))
} GROUP BY ?modifier ORDER BY DESC(?total)`,
  },
  {
    id: "provinces",
    title: "Country: provinces on the snapshot date",
    short: "Provinces",
    desc: "Provinces owned on the snapshot date and how they connect",
    needs: "Country",
    query: (x) => `SELECT ?from ?edge ?to WHERE {
  { ?from ont:owner <${x}> . BIND(<${x}> AS ?to) BIND(ont:owner AS ?edge) }
  UNION { ?from ont:owner <${x}> ; ont:adjacentTo ?to . ?to ont:owner <${x}> . BIND(ont:adjacentTo AS ?edge) FILTER(STR(?from) < STR(?to)) }
}`,
  },
  {
    id: "subjects",
    title: "Subjects and alliances",
    desc: "Every overlord-subject relation and alliance on the snapshot date",
    query: () => `SELECT ?from ?edge ?to WHERE {
  { ?r a ont:SubjectRelation ; ont:overlord ?from ; ont:subject ?to ; ont:subjectType ?edge }
  UNION { ?from ont:alliedWith ?to . FILTER(STR(?from) < STR(?to)) BIND(ont:alliedWith AS ?edge) }
}`,
  },
  {
    id: "value",
    title: "How is a value computed?",
    short: "Depends on",
    desc: "A derived value (tax income, maximum manpower, coring cost, ...) and everything it is computed from, two levels deep",
    needs: "DerivedValue",
    query: (x) => `SELECT ?from ?edge ?to WHERE {
  { <${x}> ont:dependsOn ?to . BIND(<${x}> AS ?from) BIND(ont:dependsOn AS ?edge) }
  UNION { <${x}> ont:dependsOn ?from . ?from ont:dependsOn ?to . BIND(ont:dependsOn AS ?edge) }
}`,
  },
  {
    id: "feeds",
    title: "Which computed values does a modifier feed?",
    short: "Feeds values",
    desc: "Derived values that the selected modifier key, define, or value enters, with their formulas",
    needs: "ModifierKey",
    query: (x) => `SELECT ?value ?formula ?source WHERE {
  ?v ont:dependsOn+ <${x}> ; rdfs:label ?value ; ont:formulaText ?formula . OPTIONAL { ?v ont:source ?source }
}`,
  },
  {
    id: "chain",
    title: "Event chain",
    short: "Event chain",
    desc: "Events the selected event's options trigger, and what triggers it",
    needs: "Event",
    query: (x) => `SELECT DISTINCT ?from ?edge ?to WHERE {
  { ?opt ont:partOf <${x}> ; ont:triggersEvent ?to . BIND(<${x}> AS ?from) BIND(ont:triggersEvent AS ?edge) }
  UNION { ?src ont:triggersEvent <${x}> . OPTIONAL { ?src ont:partOf ?ev } BIND(COALESCE(?ev, ?src) AS ?from) BIND(<${x}> AS ?to) BIND(ont:triggersEvent AS ?edge) }
  UNION { ?t ont:triggeredBy ?from ; ont:event <${x}> . BIND(<${x}> AS ?to) BIND(ont:triggersEvent AS ?edge) }
} LIMIT 300`,
  },
  {
    id: "conditions",
    title: "Condition logic",
    short: "Conditions",
    desc: "The selected decision's, event's, mission's, or idea group's conditions as logic trees (AND/OR/NOT, scope changes, trigger calls)",
    needs: ["Decision", "Event", "EventOption", "Mission", "MissionSeries", "IdeaGroup", "Policy", "GovernmentReform", "EstatePrivilege", "CasusBelli", "WarGoal", "DiplomaticAction"],
    query: (x) => `SELECT ?from ?edge ?to WHERE {
  { <${x}> ont:condition ?to . BIND(<${x}> AS ?from) BIND(ont:condition AS ?edge) }
  UNION { <${x}> ont:condition ?from . ?from ont:root ?to . BIND(ont:root AS ?edge) }
  UNION { <${x}> ont:condition/ont:root/ont:operand* ?from . ?from ont:operand ?to . BIND(ont:operand AS ?edge) }
  UNION { <${x}> ont:condition/ont:root/ont:operand* ?from . ?from ont:argumentRef ?to . BIND(ont:argumentRef AS ?edge) }
} LIMIT 800`,
  },
  {
    id: "trade",
    title: "Trade network",
    desc: "Trade nodes and the downstream flows between them",
    query: () => `SELECT ?from ?edge ?to WHERE { ?from ont:flowsTo ?to . BIND(ont:flowsTo AS ?edge) }`,
  },
  {
    id: "used",
    title: "Most-used modifier keys",
    desc: "Which modifier keys appear in the most grants",
    query: () => `SELECT ?modifier (COUNT(?g) AS ?grants) WHERE {
  ?g ont:modifier ?modifier .
} GROUP BY ?modifier ORDER BY DESC(?grants) LIMIT 100`,
  },
  {
    id: "kinds",
    title: "Modifier sources by kind",
    desc: "How many definitions of each kind grant modifiers",
    query: () => `SELECT ?kind (COUNT(DISTINCT ?s) AS ?sources) (COUNT(?g) AS ?grants) WHERE {
  ?s ont:grants ?g ; ont:sourceKind ?kind .
} GROUP BY ?kind ORDER BY DESC(?grants)`,
  },
  {
    id: "summary",
    title: "Dataset summary",
    desc: "Triples per named graph, and where the data came from",
    query: () => `SELECT ?graph (COUNT(*) AS ?triples) WHERE { GRAPH ?graph { ?s ?p ?o } } GROUP BY ?graph ORDER BY DESC(?triples)`,
  },
];

function runCanned(c, iri) {
  let target = iri;
  if (c.needs && !target) {
    if (c.needs === "*") target = selected || ID + "religion/catholic";
    else {
      const needs = [].concat(c.needs);
      target = selected && needs.includes(meta.get(selected)?.type) ? selected : DEFAULTS[needs[0]];
    }
  }
  const text = c.query(target);
  $("sparql").value = PREFIXES + "\n" + text;
  return run(text, { append: false });
}

function setupCanned() {
  const box = $("canned");
  for (const c of CANNED) {
    const b = document.createElement("button");
    const first = [].concat(c.needs || [])[0];
    const uses = c.needs === "*" ? ". Uses the selection" : first ? `. Uses the selected ${[].concat(c.needs).length > 1 ? "item" : typeName(first).toLowerCase()}, or a default` : "";
    const opens = c.query(ID).includes("?from") ? "graph" : "table";
    b.innerHTML = `<b>${c.title}</b><small>${c.desc}${uses}. <i>Opens a ${opens}</i></small>`;
    b.onclick = () => runCanned(c);
    box.append(b);
  }
}

// ------------------------------------------------------------------ running queries
function showError(e) {
  const metaEl = $("results-meta");
  metaEl.classList.add("error");
  metaEl.textContent = String(e.message || e);
  console.error(e);
}

async function run(text, { append = false, quiet = false } = {}) {
  const metaEl = $("results-meta");
  metaEl.classList.remove("error");
  metaEl.textContent = "Running…";
  const t0 = performance.now();
  let res;
  // the editor may already contain the prefixes; strip ours to avoid duplicates
  let body = text.startsWith(PREFIXES) ? text.slice(PREFIXES.length) : text;
  // a remote query without a LIMIT could return the whole dataset; cap it
  const capped = remote && !/\blimit\b/i.test(body) && !/^\s*(prefix\s+\S+\s*<[^>]*>\s*)*ask\b/i.test(body);
  if (capped) body += `\nLIMIT ${ROW_LIMIT}`;
  try {
    res = await q(body);
  } catch (e) {
    showError(e);
    return;
  }
  const ms = Math.round(performance.now() - t0);
  const capNote = capped && Array.isArray(res) && res.length >= ROW_LIMIT ? ` · capped at ${ROW_LIMIT}; add your own LIMIT to change it` : "";

  if (typeof res === "boolean") {
    metaEl.textContent = `ASK → ${res} (${ms} ms)`;
    $("results-table").innerHTML = "";
    return;
  }
  if (res.length && res[0].subject) {
    const edges = quadsToEdges(res);
    await addEdges(edges, { append });
    metaEl.textContent = `${res.length} triples, ${edges.length} drawn as edges (${ms} ms)${capNote}`;
    $("results-table").innerHTML = "";
    return;
  }
  const vars = [...new Set(res.flatMap((r) => [...r.keys()]))];
  if (vars.includes("from") && vars.includes("to")) {
    const edges = rowsToEdges(res);
    await addEdges(edges, { append });
    metaEl.textContent = `${edges.length} edges, ${cy.nodes().length} nodes on screen (${ms} ms)${capNote}`;
    if (res.length >= 250 && quiet) metaEl.textContent += " · neighbourhood truncated at 250 edges";
    if (quiet) $("results-table").innerHTML = "";
  } else {
    metaEl.textContent = `${res.length} rows (${ms} ms)${capNote}`;
  }
  if (!quiet) await renderTable(vars, res);
}

async function renderTable(vars, rows) {
  await hydrate(rows.flatMap((r) => [...r.values()].filter((t) => t.termType === "NamedNode").map((t) => t.value)));
  const table = document.createElement("table");
  const head = table.createTHead().insertRow();
  for (const v of vars) {
    const th = document.createElement("th");
    th.textContent = v;
    head.append(th);
  }
  const body = table.createTBody();
  for (const r of rows.slice(0, 2000)) {
    const tr = body.insertRow();
    for (const v of vars) {
      const cell = tr.insertCell();
      const t = r.get(v);
      if (!t) continue;
      if (t.termType === "NamedNode") cell.append(iriLink(t.value));
      else cell.textContent = formatValue(t);
    }
  }
  $("results-table").innerHTML = "";
  $("results-table").append(table);
}

// ------------------------------------------------------------------ search
// lower ranks sort first among equally good matches
const TYPE_RANK = ["Country", "Province", "ModifierKey", "IdeaGroup", "Area", "Region", "SuperRegion", "TradeNode",
  "Religion", "Culture"];
const rankOf = (t) => (TYPE_RANK.includes(t) ? TYPE_RANK.indexOf(t) : TYPE_RANK.length);

function setSearchIndex(entries) {
  searchIndex = entries.map((x) => {
    const m = meta.get(x.iri) || {};
    meta.set(x.iri, { ...m, label: x.label, type: x.type });
    return { ...x, hay: `${x.label} ${local(x.iri)}`.toLowerCase() };
  });
}

// remote mode: the builder's search.json lists every labelled entity
async function loadSearchJson() {
  const r = await fetch(`${SITE}data/search.json`);
  if (!r.ok) throw new Error(`data/search.json: HTTP ${r.status}`);
  const j = await r.json();
  setSearchIndex(j.items.map(([path, label, t]) => ({ iri: j.base + path, label, type: j.types[t] })));
}

async function buildSearchIndex() {
  if (remote) return;
  const rows = await q(`SELECT ?s ?label ?type WHERE {
    ?s rdfs:label ?label ; a ?type .
    FILTER(STRSTARTS(STR(?s), STR(id:)) && STRSTARTS(STR(?type), STR(ont:)))
  }`);
  const byIri = new Map();
  for (const r of rows) {
    const iri = r.get("s").value;
    const type = local(r.get("type").value);
    const prev = byIri.get(iri);
    // one entry per thing, with its most specific type
    if (!prev || (GENERIC_TYPES.has(prev.type) && !GENERIC_TYPES.has(type))) {
      byIri.set(iri, { iri, label: r.get("label").value, type });
    }
  }
  setSearchIndex([...byIri.values()]);
}

function setupSearch() {
  const input = $("search");
  const list = $("search-results");
  input.disabled = false;
  input.oninput = () => {
    const term = input.value.trim().toLowerCase();
    list.innerHTML = "";
    if (term.length < 2) return;
    const hits = searchIndex
      .filter((x) => x.hay.includes(term))
      .sort((a, b) => (b.label.toLowerCase().startsWith(term) - a.label.toLowerCase().startsWith(term))
        || a.label.length - b.label.length || rankOf(a.type) - rankOf(b.type))
      .slice(0, 40);
    for (const h of hits) {
      const li = document.createElement("li");
      li.innerHTML = `<span></span><span class="kind"></span>`;
      li.children[0].textContent = h.label;
      li.children[1].textContent = typeName(h.type);
      li.onclick = async () => {
        try {
          await run(neighbourhoodQuery(h.iri), { append: false, quiet: true });
          await select(h.iri);
        } catch (e) {
          showError(e);
        }
      };
      list.append(li);
    }
  };
}

// ------------------------------------------------------------------ boot
const CORE_FILES = ["ontology", "modifiers", "geography", "formulas", "defines", "dataset"];
// loaded on request; sizes are rough, for the 1.37 build
const OPTIONAL_FILES = [
  ["scripted-grants", "Events, decisions, missions: modifier grants, event chains, value effects (~45 MB)"],
  ["mechanics", "Units, casus belli, war goals, peace treaties, rebels, diplomatic actions (~4 MB)"],
  ["text", "Descriptions from localisation (~3 MB)"],
  ["condition-trees", "Full logic of every condition (~100 MB; slow)"],
];
let currentSnapshot = null;
let baseStatus = "";

function updateStatus() {
  const size = remote ? `${remote.triples.toLocaleString()} triples on the server` : `${store.size.toLocaleString()} triples loaded`;
  $("status").textContent = `${size} · ${currentSnapshot ? `${niceDate(currentSnapshot)} · ` : ""}${baseStatus}`;
}

async function loadFile(name) {
  const status = $("status");
  status.textContent = `Downloading ${name}.ttl…`;
  const r = await fetch(`${SITE}data/${name}.ttl`);
  if (!r.ok) throw new Error(`data/${name}.ttl: HTTP ${r.status}`);
  const text = await r.text();
  status.textContent = `Loading ${name}.ttl (${(text.length / 1e6).toFixed(0)} MB)…`;
  await new Promise((res) => setTimeout(res, 0)); // let the status repaint before the parse blocks
  store.load(text, { format: "text/turtle", to_graph_name: oxigraph.namedNode(GRAPH + name) });
}

async function datasetInfo() {
  const rows = await q(`PREFIX prov: <http://www.w3.org/ns/prov#>
    SELECT ?version ?snapshot ?wiki WHERE {
      OPTIONAL { ?d ont:gameVersion ?version }
      OPTIONAL { ?m ont:isDefaultSnapshot true ; ont:snapshotDate ?snapshot }
      OPTIONAL { ?w a prov:Entity ; rdfs:label ?wl FILTER(CONTAINS(?wl, "wiki")) BIND(REPLACE(?wl, "^.*revision ([0-9]+).*$", "$1") AS ?wiki) }
    } LIMIT 1`);
  const r = rows[0];
  return r ? { version: r.get("version")?.value, snapshot: r.get("snapshot")?.value, wiki: r.get("wiki")?.value } : {};
}

// config.json (optional) or ?endpoint=… switches to a remote SPARQL endpoint; ?local forces the in-page store
async function findEndpoint() {
  const params = new URLSearchParams(location.search);
  if (params.has("local")) return null;
  let config = {};
  try {
    const r = await fetch(`${SITE}config.json`, { cache: "no-store" });
    if (r.ok) config = await r.json();
  } catch {
    // no config: local mode
  }
  if (config.layout) layoutService = new URL(config.layout, SITE).href;
  return params.get("endpoint") || config.endpoint || null;
}

async function connectRemote(endpoint) {
  const url = new URL(endpoint, SITE).href;
  const info = await describeDataset(url);
  remote = { endpoint: url, graphs: info.graphs, triples: info.triples };
  currentSnapshot = info.defaultDate;
}

async function main() {
  const status = $("status");
  const t0 = performance.now();
  setupGraph();
  setupCanned();

  const endpoint = await findEndpoint();
  if (endpoint) {
    status.textContent = `Connecting to ${endpoint}…`;
    try {
      await connectRemote(endpoint);
      status.textContent = "Loading the search index…";
      await loadSearchJson();
    } catch (e) {
      // no server (e.g. the page is served without docker compose): fall back to the in-page store
      console.warn(`SPARQL endpoint ${endpoint} unavailable, loading files into the page instead`, e);
      remote = null;
      currentSnapshot = null;
    }
  }
  if (!remote) {
    status.textContent = "Starting SPARQL engine…";
    await init();
    store = new oxigraph.Store();
    for (const name of CORE_FILES) await loadFile(name);
  }
  const info = await datasetInfo();
  if (!remote) {
    currentSnapshot = info.snapshot;
    if (currentSnapshot) await loadFile(`state-${currentSnapshot}`);
    await buildSearchIndex();
  }
  setupSearch();

  const secs = ((performance.now() - t0) / 1000).toFixed(1);
  baseStatus = `${info.version ? `EU4 ${info.version}` : "EU4"} · ${info.wiki ? `wiki rev ${info.wiki} · ` : ""}${remote ? "connected" : "loaded"} in ${secs}s`;
  updateStatus();

  // snapshot dates: queries see one date's state at a time
  const snap = $("snapshot");
  const dates = (await q(`SELECT DISTINCT ?date WHERE { ?d ont:snapshotDate ?date ; a void:Dataset } ORDER BY ?date`)).map((r) => r.get("date").value);
  for (const d of dates) snap.add(new Option(niceDate(d), d, false, d === currentSnapshot));
  snap.hidden = dates.length < 2;
  snap.onchange = async () => {
    snap.disabled = true;
    try {
      if (!remote) store.update(`DROP SILENT GRAPH <${GRAPH}state-${currentSnapshot}>`);
      currentSnapshot = snap.value;
      if (!remote) {
        await loadFile(`state-${currentSnapshot}`);
        await buildSearchIndex();
      }
      updateStatus();
    } catch (e) {
      showError(e);
    }
    snap.disabled = false;
  };

  if (!remote) {
    const more = $("load-more");
    for (const [name, desc] of OPTIONAL_FILES) more.add(new Option(desc, name));
    more.hidden = false;
    more.onchange = async () => {
      const name = more.value;
      if (!name) return;
      more.disabled = true;
      try {
        await loadFile(name);
        more.remove(more.selectedIndex);
        await buildSearchIndex();
      } catch (e) {
        showError(e);
      }
      more.value = "";
      more.disabled = false;
      more.hidden = more.options.length < 2;
      updateStatus();
    };
  }
  $("run").disabled = false;
  $("run").onclick = () => run($("sparql").value, { append: $("append").checked });
  $("sparql").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) $("run").click();
  });
  await openFromAddress(snap, dates);
}

// Other pages link here with what to show in the address:
//   ?run=grants&on=modifier/discipline   one of the questions above, about something
//   ?show=event/flavor_fra.3122          a thing and its neighbours
//   ?query=SELECT…                       a query, run straight away
//   ?sparql                              the query editor
//   &date=1792-09-21                     the state to show, with any of these
async function openFromAddress(snap, dates) {
  const p = new URLSearchParams(location.search);
  if (dates.includes(p.get("date")) && p.get("date") !== currentSnapshot) {
    snap.value = p.get("date");
    await snap.onchange();
  }
  const iri = (path) => (path && !/[<>"{}|\\^`\s]/.test(path) ? ID + path : null);
  const question = CANNED.find((c) => c.id === p.get("run"));
  const thing = iri(p.get("show"));
  if (p.get("query")) {
    $("sparql").value = p.get("query");
    $("sparql").scrollIntoView({ block: "center" });
    await run(p.get("query"));
  } else if (thing) {
    await run(neighbourhoodQuery(thing), { append: false, quiet: true });
    await select(thing);
  } else if (question) {
    await runCanned(question, iri(p.get("on")) || undefined);
    if (iri(p.get("on"))) await select(iri(p.get("on")));
  } else {
    await runCanned(CANNED[0]);
    if (p.has("sparql")) {
      $("sparql").scrollIntoView({ block: "center" });
      $("sparql").focus({ preventScroll: true });
    }
  }
}

siteHeader(new URLSearchParams(location.search).has("sparql") ? "sparql" : "explore", { search: false });
main().catch((e) => {
  $("status").textContent = `Failed to load: ${e.message}`;
  console.error(e);
});
