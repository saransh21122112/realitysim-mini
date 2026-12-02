// The projected world. Everything that moves or changes comes from server frames; this file only draws them.
// Buildings are scenery (deterministic from the seed) and carry no simulation meaning.
import gsap from "gsap";
import * as THREE from "three";
import { CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { QUALITY } from "./chamber.js";
import { PROPS, makeKit } from "./props.js";

const HALF = 20;
const FRAME = 0.1; // seconds between server frames; used only to smooth between two received positions
const dummy = new THREE.Object3D();
const tint = new THREE.Color();

const box = (w, h, d, x = 0, y = 0, z = 0) => new THREE.BoxGeometry(w, h, d).translate(x, y, z);
const cyl = (a, b, h, n, x = 0, y = 0, z = 0) => new THREE.CylinderGeometry(a, b, h, n).translate(x, y, z).toNonIndexed();
const merge = (...parts) => mergeGeometries(parts.map((g) => (g.index ? g.toNonIndexed() : g)));

const MOVERS = {
  truck: () => merge(box(0.42, 0.34, 0.72, 0, 0.33, -0.14), box(0.4, 0.27, 0.26, 0, 0.29, 0.4),
    box(0.46, 0.08, 1.04, 0, 0.13, 0.06),
    ...[-0.32, 0.38].flatMap((z) => [-0.23, 0.23].map((x) =>
      new THREE.CylinderGeometry(0.11, 0.11, 0.07, 10).rotateZ(Math.PI / 2).translate(x, 0.11, z)))),
  packet: () => new THREE.OctahedronGeometry(0.42),
  orb: () => new THREE.SphereGeometry(0.3, 14, 10).translate(0, 0.35, 0),
  person: () => merge(cyl(0.14, 0.22, 0.55, 10, 0, 0.3), new THREE.SphereGeometry(0.17, 10, 8).translate(0, 0.76, 0)),
  dart: () => new THREE.ConeGeometry(0.24, 0.8, 8).rotateX(Math.PI / 2).translate(0, 0.35, 0),
};

const NODES = {
  hall: () => merge(box(2.3, 0.75, 1.5, 0, 0.38), box(2.1, 0.18, 1.3, 0, 0.84),
    ...[-0.7, 0, 0.7].map((x) => box(0.45, 0.14, 1.34, x, 1.0)), box(0.5, 1.5, 0.5, 1.35, 0.75, -0.4)),
  towers: () => merge(cyl(0.75, 0.95, 1.2, 6, 0, 0.6), cyl(0.28, 0.4, 2.3, 8, 0.75, 1.15, -0.4),
    cyl(0.2, 0.3, 1.8, 8, -0.7, 0.9, 0.35), box(1.9, 0.2, 1.5, 0, 0.1)),
  block: () => merge(box(1.7, 0.55, 1.7, 0, 0.28), box(1.1, 0.5, 1.1, 0, 0.8), cyl(0.05, 0.05, 1.2, 6, 0.4, 1.6, 0.4)),
  stack: () => merge(cyl(1.0, 1.0, 0.3, 24, 0, 0.15), cyl(0.8, 0.8, 0.3, 24, 0, 0.55), cyl(0.6, 0.6, 0.3, 24, 0, 0.95)),
  beacon: () => merge(cyl(0.22, 0.3, 0.16, 10, 0, 0.1), cyl(0.04, 0.04, 0.7, 6, 0, 0.5),
    new THREE.SphereGeometry(0.13, 8, 6).translate(0, 0.9, 0)),
  orb: () => merge(cyl(0.5, 0.65, 0.2, 18, 0, 0.1), new THREE.SphereGeometry(0.6, 18, 12).translate(0, 0.9, 0)),
};
const WALL = { left: -13, width: 29, height: 13, depth: -4 }; // history display for map-free simulations
const WALL_BEHIND = { height: 8, depth: -10 }; // lower and further back when pieces stand in front
const MANY = 30; // more nodes of one kind than this are drawn as one instanced mesh without labels
const FALLBACK = { node: { shape: "block", color: "#22c1b5" }, mover: { shape: "orb", color: "#ffd60a" } };

function seeded(seed) {
  let s = (seed * 2654435761) >>> 0 || 1;
  return () => { s ^= s << 13; s >>>= 0; s ^= s >> 17; s ^= s << 5; return (s >>> 0) / 4294967296; };
}

function segmentDistance(px, py, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y;
  const f = Math.max(0, Math.min(1, ((px - a.x) * dx + (py - a.y) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(px - a.x - f * dx, py - a.y - f * dy);
}

export class World {
  constructor(chamber) {
    this.chamber = chamber;
    this.root = chamber.world;
    this.agents = new Map();
    this.pointer = new THREE.Vector2(9, 9);
    this.raycaster = new THREE.Raycaster();
    this.reveal = 1;
    chamber.renderer.domElement.addEventListener("pointermove", (e) => {
      const r = chamber.renderer.domElement.getBoundingClientRect();
      this.pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    });
    // a click selects the object under the pointer; a drag (orbiting the camera) does not
    let down = null;
    const canvas = chamber.renderer.domElement;
    canvas.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; });
    canvas.addEventListener("click", (e) => {
      if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
      this.hover();
      this.onSelect?.(this.hoverId);
    });
    chamber.tickers.add((dt, now) => this.tick(dt, now));
  }

  /** Keeps a mover's label up while it is selected in the explorer or by clicking. */
  select(id) { this.selectedId = id; }

  at(node, y = 0) { return new THREE.Vector3(node.x - HALF, y, HALF - node.y); }

  clear() {
    this.root.traverse((o) => {
      if (o.isCSS2DObject) o.element.remove();
      o.geometry?.dispose();
      for (const m of [o.material].flat()) m?.dispose();
    });
    this.root.clear();
    this.agents.clear();
    this.data = null;
  }

  instanced(geometry, material, count, shadows = true) {
    const mesh = new THREE.InstancedMesh(geometry, material, Math.max(count, 1));
    mesh.count = count;
    mesh.castShadow = shadows;
    mesh.receiveShadow = shadows;
    mesh.frustumCulled = false;
    this.root.add(mesh);
    return mesh;
  }

  metal(color, glow = 0.25, extra = {}) {
    const light = this.chamber.theme.bloom === 0; // solid, saturated shapes read better on a bright floor
    return new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: light ? glow * 0.3 : glow,
      metalness: light ? 0.15 : 0.6, roughness: light ? 0.6 : 0.35, ...extra });
  }

  /** Topic colours are chosen for the dark floor. On white, deepen them; yellow would vanish, so it becomes orange. */
  paint(color) {
    tint.set(color);
    if (this.chamber.theme.tone === 1) return tint;
    const hsl = tint.getHSL({}, THREE.SRGBColorSpace);
    const yellow = hsl.h > 0.1 && hsl.h < 0.19;
    return tint.setHSL(yellow ? 0.062 : hsl.h, hsl.s, Math.min(hsl.l, 0.42), THREE.SRGBColorSpace);
  }

  addLabel(parent, text, height) {
    const element = document.createElement("div");
    element.className = "map-label";
    element.textContent = text;
    const label = new CSS2DObject(element);
    label.position.set(0, height, 0);
    parent.add(label);
    return label;
  }

  contentBox(city) {
    if (city || !this.pieceSpots.length) return null;
    const box = new THREE.Box3();
    for (const n of this.nodes.values()) box.expandByPoint(this.at(n));
    for (const s of this.pieceSpots) { // allow for a piece's own size around its centre
      box.expandByPoint(new THREE.Vector3(s.x - 7, 0, s.z - 4));
      box.expandByPoint(new THREE.Vector3(s.x + 7, 3, s.z + 3));
    }
    if (!this.nodes.size) { // room for the history display behind the pieces
      box.expandByPoint(new THREE.Vector3(WALL.left - 5, WALL_BEHIND.height, WALL_BEHIND.depth));
      box.expandByPoint(new THREE.Vector3(WALL.left + WALL.width, 0, 0));
    }
    return box;
  }

  /** The topic's own layout. Gauges shown by a piece are not also drawn as plain bars. */
  buildProps(data) {
    this.props = [];
    this.pieceSpots = [];
    this.shownByProps = new Set();
    const pieces = this.visuals.props ?? [];
    pieces.forEach((piece, i) => {
      if (!PROPS[piece.type]) return;
      const node = piece.at ? this.nodes.get(piece.at) : null;
      const [dx, dz] = piece.offset ?? [node ? 0 : (i - (pieces.length - 1) / 2) * 11, node ? 6 : 5];
      const base = node ? this.at(node) : new THREE.Vector3();
      const origin = new THREE.Vector3(base.x + dx, 0, base.z + dz);
      this.pieceSpots.push(origin);
      this.props.push(PROPS[piece.type](makeKit({ piece, origin, sizes: data.sizes ?? {}, theme: this.chamber.theme, world: this })));
      for (const label of piece.groups ? piece.groups.map((g) => g.gauge) : [piece.gauge]) this.shownByProps.add(label);
    });
  }

  pool(kind) {
    let pool = this.pools.get(kind);
    if (!pool) {
      const style = { ...FALLBACK.mover, ...this.visuals.movers?.[kind] };
      // a little self-light keeps moving things readable against the floor; colour comes per instance
      const mesh = this.instanced((MOVERS[style.shape] ?? MOVERS.orb)(),
        this.metal(0xffffff, 0, { emissive: new THREE.Color(style.color), emissiveIntensity: this.chamber.theme.tone < 1 ? 0.12 : 0.45 }), 700);
      mesh.count = 0;
      this.pools.set(kind, (pool = { mesh, ids: [], color: style.color, spin: style.shape === "packet" }));
    }
    return pool;
  }

  /** Build the scene for a server "world" message. `animate` plays the materialisation effect. */
  load(data, animate) {
    this.clear();
    this.data = data;
    this.nodes = new Map(data.nodes.map((n) => [n.id, n]));
    this.idleRoad = new THREE.Color(this.chamber.theme.idleRoad);
    this.visuals = data.visuals ?? {};
    const city = this.visuals.scenery === "city";

    // roads: one instanced strip per edge; colour is driven by live agent congestion
    this.edgeIndex = new Map();
    const roads = data.edges.map((e) => [this.nodes.get(e.from), this.nodes.get(e.to), [e.from, e.to].sort().join("|")]);
    this.roads = this.instanced(new THREE.BoxGeometry(1, 0.04, 1), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.85 }),
      roads.length, false);
    roads.forEach(([a, b, key], i) => {
      this.edgeIndex.set(key, i);
      const from = this.at(a), to = this.at(b);
      dummy.position.copy(from).add(to).multiplyScalar(0.5).setY(0.03);
      dummy.scale.set(city ? 0.13 : 0.34, 1, from.distanceTo(to));
      dummy.lookAt(to.setY(0.03));
      dummy.updateMatrix();
      this.roads.setMatrixAt(i, dummy.matrix);
      this.roads.setColorAt(i, this.idleRoad);
    });

    if (city) this.buildCity(data);

    // nodes: shape and colour come from the topic; crowded kinds are instanced
    this.structures = new Map();
    this.crowd = new Map(); // node id -> [instanced mesh, index, colour]
    const kinds = Map.groupBy(data.nodes, (n) => n.kind);
    for (const [kind, members] of kinds) {
      const style = { ...FALLBACK.node, ...this.visuals.nodes?.[kind] };
      const shape = NODES[style.shape] ?? NODES.block;
      if (members.length > MANY) {
        const mesh = this.instanced(shape(), this.metal(0xffffff, 0, { emissive: 0x24506f, emissiveIntensity: 0.8 }), members.length);
        members.forEach((n, i) => {
          dummy.position.copy(this.at(n));
          dummy.rotation.set(0, 0, 0);
          dummy.scale.setScalar(members.length > 150 ? 0.55 : 0.9);
          dummy.updateMatrix();
          mesh.setMatrixAt(i, dummy.matrix);
          mesh.setColorAt(i, this.paint(style.color));
          this.crowd.set(n.id, [mesh, i, style.color]);
        });
        continue;
      }
      for (const node of members) {
        const mesh = new THREE.Mesh(shape(), this.metal(this.paint(style.color).getHex(), 0.34));
        mesh.position.copy(this.at(node));
        mesh.scale.setScalar(city ? 1 : 1.7);
        mesh.castShadow = true;
        mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, 25),
          new THREE.LineBasicMaterial({ color: this.chamber.theme.tone < 1 ? 0x0a2d5c : 0xe8fbff, transparent: true, opacity: 0.5 })));
        if (style.shape !== "beacon" || members.length <= 12) this.addLabel(mesh, node.label, 2.2);
        this.root.add(mesh);
        this.structures.set(node.id, mesh);
      }
    }

    this.buildProps(data);
    this.gaugeBars = new Map();
    this.pools = new Map(); // mover kind -> instanced mesh, created when first seen
    this.agentScale = city ? 1.45 : 1.9;

    // route of the hovered vehicle, and rain
    this.route = new THREE.Line(new THREE.BufferGeometry(),
      new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.8 }));
    this.root.add(this.route);
    const drops = 900, rain = new Float32Array(drops * 6);
    for (let i = 0; i < drops; i++) {
      const x = (Math.random() - 0.5) * 44, y = Math.random() * 12, z = (Math.random() - 0.5) * 44;
      rain.set([x, y, z, x - 0.08, y - 0.55, z], i * 6);
    }
    this.rain = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(rain, 3)),
      new THREE.LineBasicMaterial({ color: 0x8fb8e8, transparent: true, opacity: 0.35 }));
    this.rain.visible = false;
    this.root.add(this.rain);
    const tipElement = document.createElement("div");
    tipElement.className = "map-label tip";
    this.tip = new CSS2DObject(tipElement);
    this.tip.visible = false;
    this.root.add(this.tip);
    // a flat ring on the ground under the selected object; drawn over everything so it is never hidden by buildings
    this.ring = new THREE.Mesh(new THREE.RingGeometry(1.2, 1.65, 40).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: 0x38d4f0, transparent: true, opacity: 0.95, side: THREE.DoubleSide, depthTest: false }));
    this.ring.renderOrder = 5;
    this.ring.visible = false;
    this.root.add(this.ring);

    if (!data.nodes.length && !data.has_visuals) {
      const note = this.addLabel(this.root, "This simulation records no visual replay. Run experiments to see its results.", 4);
      note.element.classList.add("tip");
    }
    // frame each topic once, when it opens; later rebuilds (live changes, theme) keep the user's view
    if (this.framed !== data.scenario_id) {
      this.framed = data.scenario_id;
      this.chamber.frameContent(this.contentBox(city));
    }
    this.reveal = animate ? 0 : 1;
    if (this.reveal === 0) {
      this.root.scale.set(1, 0.02, 1);
      gsap.to(this.root.scale, { y: 1, duration: 0.5, ease: "power3.out", onComplete: () => { this.reveal = 1; } });
    } else this.root.scale.set(1, 1, 1);
  }

  buildCity(data) {
    const random = seeded(data.seed + 17);
    const density = QUALITY[this.chamber.quality].buildings;
    const nodes = data.nodes;
    const links = data.edges.map((e) => [this.nodes.get(e.from), this.nodes.get(e.to)]);
    const spots = [];
    for (let gx = 0.6; gx < 40; gx += 1.15) {
      for (let gy = 0.6; gy < 40; gy += 1.15) {
        if (random() > density * 0.62) continue;
        if (nodes.some((n) => Math.hypot(n.x - gx, n.y - gy) < 1.25)) continue;
        if (links.some(([a, b]) => segmentDistance(gx, gy, a, b) < 0.5)) continue;
        const downtown = Math.max(0, 1 - Math.hypot(gx - 20, gy - 20) / 20);
        spots.push([gx, gy, 0.25 + random() * 0.8 + downtown * downtown * random() * 3, 0.45 + random() * 0.35]);
      }
    }
    const towers = this.instanced(box(1, 1, 1, 0, 0.5), new THREE.MeshStandardMaterial({
      color: this.chamber.theme.tower, metalness: 0.6, roughness: 0.35, emissive: this.chamber.theme.towerGlow,
      emissiveIntensity: 0.55, transparent: true, opacity: 0.9 }), spots.length);
    const crowns = this.instanced(box(1, 0.035, 1), new THREE.MeshBasicMaterial({ color: this.chamber.theme.crown, transparent: true,
      opacity: 0.7 }), spots.length, false);
    spots.forEach(([x, y, height, width], i) => {
      dummy.rotation.set(0, 0, 0);
      dummy.position.set(x - HALF, 0, HALF - y);
      dummy.scale.set(width, height, width);
      dummy.updateMatrix();
      towers.setMatrixAt(i, dummy.matrix);
      dummy.position.y = height;
      dummy.scale.set(width * 1.02, 1, width * 1.02);
      dummy.updateMatrix();
      crowns.setMatrixAt(i, dummy.matrix);
    });
    // decorative highway grid (not part of the travel model)
    const points = [];
    for (let v = -20; v <= 20; v += 10) points.push(-20, 0.02, v, 20, 0.02, v, v, 0.02, -20, v, 0.02, 20);
    this.root.add(new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position",
      new THREE.Float32BufferAttribute(points, 3)), new THREE.LineBasicMaterial({ color: this.chamber.theme.street, transparent: true, opacity: 0.7 })));
  }

  /** Apply one authoritative state frame. */
  frame(state, snap) {
    if (!this.data) return;
    this.state = state;
    const now = performance.now() / 1000;
    const seen = new Set();
    const load = new Map();
    for (const a of state.agents) {
      seen.add(a.id);
      const to = this.at(a, this.pool(a.kind).spin ? 1.05 : 0.05);
      let item = this.agents.get(a.id);
      if (!item) this.agents.set(a.id, (item = { from: to.clone(), to: to.clone(), position: to.clone(), heading: 0,
        shade: 1 - 0.07 * (this.agents.size % 5) }));
      // jumps (seek, new trip) are shown immediately instead of being animated across the map
      const jump = snap || !state.playing || item.position.distanceTo(to) > 6;
      item.from.copy(jump ? to : item.position);
      item.to.copy(to);
      item.since = now;
      if (a.tx !== undefined) item.heading = Math.atan2(a.tx - a.x, -(a.ty - a.y));
      item.info = a;
      if (a.road) {
        const key = [...a.road].sort().join("|");
        load.set(key, Math.max(load.get(key) ?? 0, a.congestion));
      }
    }
    for (const id of this.agents.keys()) if (!seen.has(id)) this.agents.delete(id);
    const [free, slow, jam] = this.chamber.theme.road;
    for (const [key, index] of this.edgeIndex) {
      const c = load.get(key);
      this.roads.setColorAt(index, c === undefined ? this.idleRoad : tint.set(c < 1.2 ? free : c < 1.6 ? slow : jam));
    }
    if (this.roads.instanceColor) this.roads.instanceColor.needsUpdate = true;

    this.drawGauges(state.gauges);
    // fresh warnings from server events light up the node they happened at
    if (this.crowd.size) {
      const touched = new Set();
      for (const [mesh, i, color] of this.crowd.values()) { mesh.setColorAt(i, this.paint(color)); touched.add(mesh); }
      for (const e of state.events) {
        const hit = e.level !== "info" && this.crowd.get(e.node);
        if (hit) hit[0].setColorAt(hit[1], tint.set(0xff8a30));
      }
      for (const mesh of touched) mesh.instanceColor.needsUpdate = true;
    }
    const alarmed = new Map(state.events.filter((e) => e.level !== "info" && state.t - e.t < state.duration / 40)
      .map((e) => [e.node, e.level]));
    for (const [id, mesh] of this.structures) {
      mesh.userData.base ??= mesh.material.emissive.getHex();
      const level = alarmed.get(id);
      mesh.material.emissive.setHex(level ? (level === "bad" ? 0xff3344 : 0xff9a2a) : mesh.userData.base);
      mesh.material.emissiveIntensity = level ? 0.9 : 0.34;
    }
    // chamber effects are switched on by whichever timed changes declare one
    const rain = this.data.effects.rain.filter((c) => c.t <= state.t).at(-1)?.value ?? 0;
    this.rain.visible = rain > 0;
    this.rain.material.opacity = 0.15 + 0.45 * Math.min(1, rain);
  }

  /** Gauges tied to a node stand beside it. The rest form a holographic readout, which is the whole
      display for simulations that have no map: a column per measure plus its recent history. */
  drawGauges(gauges) {
    const byLabel = new Map(gauges.map((g) => [g.label, g]));
    for (const update of this.props) update(byLabel);
    const free = gauges.filter((g) => !this.nodes.has(g.node));
    const solo = this.nodes.size === 0;
    const palette = [0x59e0a8, 0x56d4f0, 0x8f8ff0, 0xe583b5, 0xe5ad4e, 0x4d87e0];
    for (const g of gauges) {
      // map-free topics keep every history curve; the bar is skipped when a piece already shows the value
      const covered = this.shownByProps.has(g.label);
      if (covered && !(solo && !this.nodes.has(g.node))) continue;
      let item = this.gaugeBars.get(g.label);
      if (!item) {
        const bar = new THREE.Mesh(box(1, 1, 1, 0, 0.5), this.metal(0x59e0a8, 0.65, { transparent: true, opacity: 0.85 }));
        item = { bar, base: 0x59e0a8 };
        const node = this.nodes.get(g.node);
        if (node) {
          const slot = [...this.gaugeBars.values()].filter((b) => b.node === g.node).length;
          item.node = g.node;
          bar.position.copy(this.at(node));
          bar.position.x += 2.4 + slot * 0.6;
          bar.scale.set(0.35, 1, 0.35);
        } else {
          const slot = free.indexOf(g), spread = Math.min(9, 32 / Math.max(free.length, 1));
          item.base = palette[slot % palette.length];
          bar.position.set((slot - (free.length - 1) / 2) * spread, 0, solo ? 13 : 18);
          bar.scale.set(solo ? 2.2 : 0.8, 1, solo ? 2.2 : 0.8);
          item.label = this.addLabel(this.root, "", 0);
          item.trail = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: item.base }));
          item.slot = slot;
          if (solo) {
            this.root.add(item.trail);
            item.tag = this.addLabel(this.root, g.label, 0); // names each curve, so colour is never the only key
          }
        }
        this.root.add(bar);
        this.gaugeBars.set(g.label, item);
      }
      const level = Math.max(0.01, Math.min(1, g.value / g.max));
      const height = level * (solo && !item.node ? 4.5 : 5);
      item.bar.scale.y = height;
      item.bar.visible = !covered;
      const color = g.high !== null && level >= g.high ? 0xffb347 : g.low !== null && level <= g.low ? 0xff5d62 : item.base;
      item.bar.material.color.set(color);
      item.bar.material.emissive.set(color);
      if (!item.label) continue;
      item.label.element.textContent = covered ? "" : `${g.label}: ${Math.round(g.value).toLocaleString()}`;
      item.label.position.set(item.bar.position.x, height + 1, item.bar.position.z);
      if (solo) { // history as stacked lanes on one upright plane: each measure has its own band, so none can cross
        const wall = this.props.length ? WALL_BEHIND : WALL;
        const lane = wall.height / free.length, base = 0.6 + (free.length - 1 - item.slot) * lane;
        item.trail.geometry.dispose();
        item.trail.geometry = new THREE.BufferGeometry().setFromPoints(g.trail.map(([t, v]) => new THREE.Vector3(
          WALL.left + WALL.width * (t / (this.state.duration || 1)),
          base + lane * 0.8 * Math.max(0, Math.min(1, v / g.max)), wall.depth)));
        item.tag.position.set(WALL.left - 4.5, base + lane * 0.35, wall.depth);
      }
    }
  }

  tick(dt, now) {
    if (!this.data) return;
    for (const pool of this.pools.values()) pool.ids.length = 0;
    for (const [id, item] of this.agents) {
      const f = Math.min(1, (now - item.since) / FRAME);
      item.position.lerpVectors(item.from, item.to, f);
      const pool = this.pool(item.info.kind);
      const index = pool.ids.length;
      if (index >= 700) continue; // shortcut: 700 movers per kind, raise if a topic needs more
      dummy.position.copy(item.position);
      dummy.rotation.set(0, pool.spin ? now : item.heading, 0);
      dummy.scale.setScalar(this.agentScale);
      dummy.updateMatrix();
      pool.mesh.setMatrixAt(index, dummy.matrix);
      pool.mesh.setColorAt(index, item.info.down ? tint.set(this.chamber.theme.road[2]) : this.paint(pool.color).multiplyScalar(item.shade));
      pool.ids.push(id);
    }
    for (const { mesh, ids } of this.pools.values()) {
      mesh.count = ids.length;
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
      mesh.boundingSphere = null;
    }
    if (this.rain.visible) {
      const p = this.rain.geometry.attributes.position;
      for (let i = 0; i < p.count; i += 2) {
        let y = p.getY(i) - dt * 14;
        if (y < 0.6) y += 12;
        p.setY(i, y);
        p.setY(i + 1, y - 0.55);
      }
      p.needsUpdate = true;
    }
    this.hover();
  }

  hover() {
    const picked = this.selectedId;
    const node = picked && this.nodes?.get(picked);
    const at = picked && (this.agents.get(picked)?.position ?? (node && this.at(node, 0)));
    if (this.ring) {
      this.ring.visible = Boolean(at);
      if (at) { this.ring.position.set(at.x, 0.12, at.z); this.ring.scale.setScalar(node ? 1.5 : 1); }
    }
    this.raycaster.setFromCamera(this.pointer, this.chamber.camera);
    let id = null;
    for (const { mesh, ids } of this.pools.values()) {
      const hit = mesh.count ? this.raycaster.intersectObject(mesh, false)[0] : null;
      if (hit) { id = ids[hit.instanceId]; break; }
    }
    this.hoverId = id;
    const item = (id ?? this.selectedId) && this.agents.get(id ?? this.selectedId);
    this.tip.visible = Boolean(item);
    this.route.visible = false;
    if (!item) return;
    const a = item.info;
    this.tip.position.copy(item.position).add(new THREE.Vector3(0, 2.2, 0));
    this.tip.element.textContent = [a.id, a.status, a.speed !== null ? `${a.speed.toFixed(0)} km/h` : null,
      `Position x ${a.x.toFixed(1)}, y ${a.y.toFixed(1)}`, a.moving ? `Delay factor ${a.congestion.toFixed(2)}x` : null]
      .filter(Boolean).join("\n");
    if (a.road) {
      this.route.geometry.dispose();
      this.route.geometry = new THREE.BufferGeometry().setFromPoints(a.road.map((n) => this.at(this.nodes.get(n), 0.3)));
      this.route.visible = true;
    }
  }
}
