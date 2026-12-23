// Province maps, drawn from the province positions in the data. Each province is a disc round its position, cut where it
// meets its neighbours' discs (a Voronoi cell of limited size), so no artwork from the game is needed.
import { ask, h, svg, hrefFor, mute, mix } from "./site.js";

const RADIUS = 13.5; // in map pixels
const SIDES = 16; // of the polygon standing in for a disc
const SEA = "#1d3542";
const UNOWNED = "#2c4653";

// ------------------------------------------------------------------ geometry
// cells: [{points: [[x, y], ...], beside: [index of the province across each edge, or -1]}]
function buildCells(ps) {
  const size = RADIUS * 2;
  const grid = new Map();
  const at = (x, y) => `${Math.floor(x / size)},${Math.floor(y / size)}`;
  ps.forEach((p, i) => {
    const k = at(p.x, p.y);
    if (!grid.has(k)) grid.set(k, []);
    grid.get(k).push(i);
  });
  const disc = Array.from({ length: SIDES }, (_, i) => [RADIUS * Math.cos((i * 2 * Math.PI) / SIDES), RADIUS * Math.sin((i * 2 * Math.PI) / SIDES)]);
  return ps.map((p, i) => {
    let points = disc.map(([x, y]) => [p.x + x, p.y + y]);
    let beside = points.map(() => -1);
    const near = [];
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) near.push(...(grid.get(at(p.x + dx * size, p.y + dy * size)) || []));
    for (const j of near) {
      const nx = ps[j].x - p.x;
      const ny = ps[j].y - p.y;
      const d2 = nx * nx + ny * ny;
      if (j === i || d2 === 0 || d2 >= size * size) continue;
      // keep the side of the halfway line that is nearer to p
      const side = ([x, y]) => (x - p.x) * nx + (y - p.y) * ny - d2 / 2;
      const outPoints = [];
      const outBeside = [];
      for (let a = 0; a < points.length; a++) {
        const v = points[a];
        const w = points[(a + 1) % points.length];
        const sv = side(v);
        const sw = side(w);
        const cross = () => [v[0] + ((w[0] - v[0]) * sv) / (sv - sw), v[1] + ((w[1] - v[1]) * sv) / (sv - sw)];
        if (sv <= 0) {
          outPoints.push(v);
          outBeside.push(beside[a]);
          if (sw > 0) {
            outPoints.push(cross());
            outBeside.push(j);
          }
        } else if (sw <= 0) {
          outPoints.push(cross());
          outBeside.push(beside[a]);
        }
      }
      points = outPoints;
      beside = outBeside;
    }
    return { points, beside };
  });
}

let land = null;
function loadLand() {
  land ||= (async () => {
    const rows = await ask("SELECT ?p ?x ?y ?name WHERE { ?p ont:mapX ?x ; ont:mapY ?y ; ont:isWater false ; rdfs:label ?name }", null, ["geography"]);
    // the game's map has y pointing up; provinces parked in the corner are unused
    const provinces = rows.map((r) => ({ iri: r.p, name: r.name, x: Number(r.x), y: -Number(r.y) })).filter((p) => p.x > 5 || p.y < -5);
    return { provinces, cells: buildCells(provinces) };
  })();
  land.catch(() => { land = null; });
  return land;
}

const r1 = (n) => Math.round(n * 10) / 10;
const outline = (points) => `M${points.map(([x, y]) => `${r1(x)} ${r1(y)}`).join("L")}Z`;
const segment = (cell, e) => {
  const [a, b] = [cell.points[e], cell.points[(e + 1) % cell.points.length]];
  return `M${r1(a[0])} ${r1(a[1])}L${r1(b[0])} ${r1(b[1])}`;
};

// ------------------------------------------------------------------ data for one date
export async function loadWorld(date) {
  const [{ provinces, cells }, owned, names] = await Promise.all([
    loadLand(),
    ask("SELECT ?p ?o WHERE { ?p ont:owner ?o }", date, [`state-${date}`]),
    ask("SELECT ?c ?name ?colour WHERE { ?c a ont:Country ; rdfs:label ?name . OPTIONAL { ?c ont:colour ?colour } }", null, ["geography"]),
  ]);
  const owner = new Map(owned.map((r) => [r.p, r.o]));
  const countries = new Map(names.map((r) => [r.c, { iri: r.c, name: r.name, colour: mute(r.colour), provinces: [] }]));
  provinces.forEach((p, i) => countries.get(owner.get(p.iri))?.provinces.push(i));
  return { date, provinces, cells, countries, owners: provinces.map((p) => owner.get(p.iri) || null) };
}

// The same map with religions in place of countries, so that every province is coloured by what it follows
export async function loadFaiths(date) {
  const [{ provinces, cells }, followed, names] = await Promise.all([
    loadLand(),
    ask("SELECT ?p ?r WHERE { ?p ont:religion ?r ; ont:mapX ?x }", date, [`state-${date}`, "geography"]),
    ask("SELECT ?r ?name ?colour WHERE { ?r a ont:Religion ; rdfs:label ?name . OPTIONAL { ?r ont:colour ?colour } }", null, ["geography"]),
  ]);
  const faith = new Map(followed.map((r) => [r.p, r.r]));
  const religions = new Map(names.map((r) => [r.r, { iri: r.r, name: r.name, colour: mute(r.colour), provinces: [] }]));
  provinces.forEach((p, i) => religions.get(faith.get(p.iri))?.provinces.push(i));
  return { date, provinces, cells, countries: religions, owners: provinces.map((p) => faith.get(p.iri) || null) };
}

// groups of touching provinces, largest first
function clusters(world, indices) {
  const mine = new Set(indices);
  const groups = [];
  while (mine.size) {
    const [first] = mine;
    mine.delete(first);
    const group = [first];
    for (let i = 0; i < group.length; i++) {
      for (const j of world.cells[group[i]].beside) {
        if (mine.delete(j)) group.push(j);
      }
    }
    groups.push(group);
  }
  return groups.sort((a, b) => b.length - a.length);
}

const bounds = (world, indices) => {
  const xs = indices.map((i) => world.provinces[i].x);
  const ys = indices.map((i) => world.provinces[i].y);
  return { x1: Math.min(...xs) - RADIUS, x2: Math.max(...xs) + RADIUS, y1: Math.min(...ys) - RADIUS, y2: Math.max(...ys) + RADIUS };
};

// ------------------------------------------------------------------ drawing
// focus: the country the map is about. near: countries kept bright; the rest fade (with no `near`, nothing fades).
// frame: {x1, x2, y1, y2} to show; by default the focus and what's round it. controls: zoom buttons and dragging.
// spot: one province to pick out (its identifier) in place of a country. opens: what a click opens, "owner" or
// "province"; a click on the country in focus always opens the province.
export function drawMap(world, { label, focus = null, near = null, frame = null, controls = true, fill = false, spot = null, opens = "owner", world: wholeWorld = false }) {
  const { cells, countries, owners, provinces } = world;
  const spotted = spot ? provinces.findIndex((p) => p.iri === spot) : -1;
  const picture = svg("svg", { role: "img", "aria-label": label, preserveAspectRatio: "xMidYMid slice" });

  const shade = (c) => (near && c.iri !== focus && !near.has(c.iri) ? mix(c.colour, SEA, 0.7) : c.colour);
  const unowned = [];
  owners.forEach((o, i) => o || unowned.push(i));
  picture.append(svg("path", { d: unowned.map((i) => outline(cells[i].points)).join(""), fill: UNOWNED, stroke: UNOWNED, class: opens === "province" ? "seam land" : "seam" }, svg("title")));
  for (const c of countries.values()) {
    if (!c.provinces.length) continue;
    const colour = shade(c);
    const path = svg("path", { d: c.provinces.map((i) => outline(cells[i].points)).join(""), fill: colour, stroke: colour, class: "seam land", "data-country": c.iri }, svg("title"));
    picture.append(path);
  }
  let borders = "";
  let around = "";
  cells.forEach((cell, i) => cell.beside.forEach((j, e) => {
    if (j >= 0 && j > i && owners[i] !== owners[j]) borders += segment(cell, e);
    if (spotted < 0 ? focus && owners[i] === focus && (j < 0 || owners[j] !== focus) : i === spotted) around += segment(cell, e);
  }));
  picture.append(svg("path", { d: borders, class: "border" }));
  if (around) picture.append(svg("path", { d: around, class: "around" }));
  const names = svg("g", { class: "names", "aria-hidden": "true" });
  picture.append(names);
  // the province under the pointer is the one whose position is nearest
  const under = (e) => {
    const at = new DOMPoint(e.clientX, e.clientY).matrixTransform(picture.getScreenCTM().inverse());
    let best = -1;
    let least = Infinity;
    provinces.forEach((p, i) => {
      const d = (p.x - at.x) ** 2 + (p.y - at.y) ** 2;
      if (d < least) [best, least] = [i, d];
    });
    return best;
  };
  picture.addEventListener("click", (e) => {
    if (dragged || !e.target.closest(".land")) return;
    const i = under(e);
    const iri = opens === "province" || (focus && owners[i] === focus && focus.includes("/country/")) ? provinces[i].iri : owners[i];
    if (iri) location.assign(`${hrefFor(iri)}?date=${world.date}`);
  });
  picture.addEventListener("pointermove", (e) => {
    const title = e.target.tagName === "path" && e.target.querySelector("title");
    if (!title) return;
    const i = under(e);
    title.textContent = [provinces[i].name, countries.get(owners[i])?.name].filter(Boolean).join(", ");
  });

  // what to show
  const home = frame || (spotted >= 0 ? roundAbout(provinces[spotted]) : frameFor(world, focus));
  let view = null;
  const box = h("div", { class: `map${fill ? " fill" : ""}` }, picture);

  const apply = () => {
    const { clientWidth: w, clientHeight: hh } = box;
    if (!w || !hh || !view) return;
    picture.setAttribute("viewBox", `${view.cx - w / view.scale / 2} ${view.cy - hh / view.scale / 2} ${w / view.scale} ${hh / view.scale}`);
    placeNames(world, names, { ...view, w, h: hh }, { focus, near, spotted });
  };
  const reset = () => {
    const { clientWidth: w, clientHeight: hh } = box;
    if (!w || !hh) return;
    // a set frame fills the box (Home); otherwise all of it is shown
    const fit = frame && !wholeWorld ? Math.max : Math.min;
    const scale = fit(w / (home.x2 - home.x1), hh / (home.y2 - home.y1));
    const cy = (home.y1 + home.y2) / 2;
    // on a narrow screen a set frame keeps its left (western) side
    view = { cx: frame && !wholeWorld ? home.x1 + w / scale / 2 : (home.x1 + home.x2) / 2, cy, scale };
    apply();
  };
  let touched = false;
  new ResizeObserver(() => (touched ? apply() : reset())).observe(box);

  let dragged = false;
  if (controls) {
    const zoom = (by) => {
      touched = true;
      view.scale = Math.min(20, Math.max(0.1, view.scale * by));
      apply();
    };
    const button = (text, name, fn) => h("button", { type: "button", "aria-label": name, title: name, onclick: fn }, text);
    box.append(h("div.zoom", {}, button("+", "Zoom in", () => zoom(1.5)), button("−", "Zoom out", () => zoom(1 / 1.5)),
      focus && !frame && button("World", "Show the whole world", () => {
        touched = true;
        view = { cx: 2816, cy: -1100, scale: Math.min(box.clientWidth / 5632, box.clientHeight / 1900) };
        apply();
      }),
      button("Reset", "Reset the map", () => {
        touched = false;
        reset();
      })));
    // a mouse drags the map; touch scrolls the page, and has the buttons
    picture.addEventListener("pointerdown", (e) => {
      dragged = false;
      if (e.pointerType !== "mouse" || e.button !== 0) return;
      const from = { x: e.clientX, y: e.clientY, cx: view.cx, cy: view.cy };
      const move = (m) => {
        const dx = m.clientX - from.x;
        const dy = m.clientY - from.y;
        if (!dragged && Math.hypot(dx, dy) < 5) return;
        dragged = true;
        touched = true;
        view.cx = from.cx - dx / view.scale;
        view.cy = from.cy - dy / view.scale;
        apply();
      };
      const up = () => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
    });
    picture.classList.add("draggable");
  }
  return box;
}

// the biggest group of provinces with only short gaps between them, so a country split in two by a subject is seen whole
function mainland(world, indices) {
  const left = new Set(indices);
  let best = [];
  while (left.size) {
    const [first] = left;
    left.delete(first);
    const group = [first];
    for (let i = 0; i < group.length; i++) {
      const p = world.provinces[group[i]];
      for (const j of left) {
        const o = world.provinces[j];
        if (Math.hypot(p.x - o.x, p.y - o.y) < RADIUS * 5) {
          left.delete(j);
          group.push(j);
        }
      }
    }
    if (group.length > best.length) best = group;
  }
  return best;
}

export const WORLD = { x1: 0, x2: 5632, y1: -2020, y2: -120 };
const roundAbout = (p) => ({ x1: p.x - 125, x2: p.x + 125, y1: p.y - 90, y2: p.y + 90 });

// A country's main block of land and the neighbours round it, but not its colonies across the sea
function frameFor(world, focus) {
  const c = world.countries.get(focus);
  if (!c?.provinces.length) return { x1: 2690, x2: 3620, y1: -1640, y2: -1290 };
  const b = bounds(world, mainland(world, c.provinces));
  const margin = Math.max(45, 0.22 * Math.max(b.x2 - b.x1, b.y2 - b.y1));
  const f = { x1: b.x1 - margin, x2: b.x2 + margin, y1: b.y1 - margin, y2: b.y2 + margin };
  const widen = (a, z, least) => {
    const lack = Math.max(0, least - (f[z] - f[a])) / 2;
    f[a] -= lack;
    f[z] += lack;
  };
  widen("x1", "x2", 230);
  widen("y1", "y2", 170);
  return f;
}

// Names go on the biggest visible countries, sized to the screen, and never on top of each other
function placeNames(world, group, view, { focus, near, spotted }) {
  const x1 = view.cx - view.w / view.scale / 2;
  const y1 = view.cy - view.h / view.scale / 2;
  const visible = (i) => {
    const p = world.provinces[i];
    return p.x > x1 && p.x < x1 + view.w / view.scale && p.y > y1 && p.y < y1 + view.h / view.scale;
  };
  const wanted = [];
  for (const c of world.countries.values()) {
    const seen = c.provinces.filter(visible);
    if (!seen.length || (near && c.iri !== focus && !near.has(c.iri))) continue;
    const block = clusters(world, seen)[0];
    const b = bounds(world, block);
    const width = (b.x2 - b.x1) * view.scale;
    const size = Math.min(26, Math.max(13, Math.sqrt(block.length) * 5 * Math.sqrt(view.scale)));
    const important = c.iri === focus ? 2 : near?.has(c.iri) ? 1 : 0;
    const textWidth = c.name.length * size * 0.52;
    if (!important && textWidth > width * 1.15) continue;
    wanted.push({ c, block, size, textWidth, rank: important * 1e6 + block.length });
  }
  if (spotted >= 0 && visible(spotted)) {
    const { name } = world.provinces[spotted];
    wanted.push({ c: { name }, block: [spotted], size: 18, textWidth: name.length * 18 * 0.52, rank: 1e9 });
  }
  wanted.sort((a, b) => b.rank - a.rank);
  const taken = [];
  group.replaceChildren();
  for (const { c, block, size, textWidth } of wanted.slice(0, 60)) {
    const mx = block.reduce((s, i) => s + world.provinces[i].x, 0) / block.length;
    const my = block.reduce((s, i) => s + world.provinces[i].y, 0) / block.length;
    // from the middle outwards, the first province where the name fits
    const spots = block.map((i) => world.provinces[i]).sort((p, q) => Math.hypot(p.x - mx, p.y - my) - Math.hypot(q.x - mx, q.y - my));
    for (const p of spots.slice(0, 12)) {
      const half = textWidth / 2 + 4;
      const sx = Math.min(view.w - half, Math.max(half, (p.x - x1) * view.scale));
      const sy = Math.min(view.h - size, Math.max(size, (p.y - y1) * view.scale));
      const r = [sx - half, sy - size * 0.6, sx + half, sy + size * 0.6];
      if (taken.some((t) => r[0] < t[2] && r[2] > t[0] && r[1] < t[3] && r[3] > t[1])) continue;
      taken.push(r);
      const text = svg("text", { x: x1 + sx / view.scale, y: y1 + sy / view.scale, "font-size": size / view.scale, "stroke-width": 4 / view.scale });
      text.textContent = c.name;
      group.append(text);
      break;
    }
  }
}
