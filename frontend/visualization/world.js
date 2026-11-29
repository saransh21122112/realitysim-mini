// The projected world. Everything that moves or changes comes from server frames; this file only draws them.
// Buildings are scenery (deterministic from the seed) and carry no simulation meaning.
import * as THREE from "three";
import { CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { QUALITY } from "./chamber.js";

const HALF = 20;
const FRAME = 0.1; // seconds between server frames; used only to smooth between two received positions
const roadColor = (c) => (c < 1.2 ? 0x35d6ff : c < 1.6 ? 0xffb347 : 0xff5d62);
const BODY = [0x58d8ff, 0x7ea2ff, 0x63e6b4, 0xb59bff, 0x9fe0ff, 0x4f9dff];
const IDLE_ROAD = new THREE.Color(0x12365c);
const dummy = new THREE.Object3D();
const tint = new THREE.Color();

const box = (w, h, d, x = 0, y = 0, z = 0) => new THREE.BoxGeometry(w, h, d).translate(x, y, z);
const cyl = (a, b, h, n, x = 0, y = 0, z = 0) => new THREE.CylinderGeometry(a, b, h, n).translate(x, y, z).toNonIndexed();
const merge = (...parts) => mergeGeometries(parts.map((g) => (g.index ? g.toNonIndexed() : g)));

const truck = () => merge(box(0.42, 0.34, 0.72, 0, 0.33, -0.14), box(0.4, 0.27, 0.26, 0, 0.29, 0.4),
  box(0.46, 0.08, 1.04, 0, 0.13, 0.06),
  ...[-0.32, 0.38].flatMap((z) => [-0.23, 0.23].map((x) =>
    new THREE.CylinderGeometry(0.11, 0.11, 0.07, 10).rotateZ(Math.PI / 2).translate(x, 0.11, z))));

const STRUCTURES = {
  warehouse: () => merge(box(2.3, 0.75, 1.5, 0, 0.38), box(2.1, 0.18, 1.3, 0, 0.84),
    ...[-0.7, 0, 0.7].map((x) => box(0.45, 0.14, 1.34, x, 1.0)), box(0.5, 1.5, 0.5, 1.35, 0.75, -0.4)),
  supplier: () => merge(cyl(0.75, 0.95, 1.2, 6, 0, 0.6), cyl(0.28, 0.4, 2.3, 8, 0.75, 1.15, -0.4),
    cyl(0.2, 0.3, 1.8, 8, -0.7, 0.9, 0.35), box(1.9, 0.2, 1.5, 0, 0.1)),
  facility: () => merge(box(1.7, 0.55, 1.7, 0, 0.28), box(1.1, 0.5, 1.1, 0, 0.8), cyl(0.05, 0.05, 1.2, 6, 0.4, 1.6, 0.4)),
};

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
    chamber.tickers.add((dt, now) => this.tick(dt, now));
  }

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
    return new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: glow, metalness: 0.6,
      roughness: 0.35, ...extra });
  }

  /** Build the scene for a server "world" message. `animate` plays the materialisation effect. */
  load(data, animate) {
    this.clear();
    this.data = data;
    this.nodes = new Map(data.nodes.map((n) => [n.id, n]));
    const city = data.style === "city";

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
      this.roads.setColorAt(i, IDLE_ROAD);
    });

    if (city) this.buildCity(data);

    // customers (instanced beacons) and structures
    const customers = data.nodes.filter((n) => n.kind === "customer" && city);
    const beacons = this.instanced(merge(cyl(0.22, 0.3, 0.16, 10, 0, 0.1), cyl(0.04, 0.04, 0.7, 6, 0, 0.5),
      new THREE.SphereGeometry(0.13, 8, 6).translate(0, 0.9, 0)), this.metal(0x8fd8ff, 0.7), customers.length);
    this.customerIndex = new Map();
    customers.forEach((n, i) => {
      dummy.position.copy(this.at(n));
      dummy.rotation.set(0, 0, 0);
      dummy.scale.setScalar(customers.length > 150 ? 0.55 : 1);
      dummy.updateMatrix();
      beacons.setMatrixAt(i, dummy.matrix);
      beacons.setColorAt(i, tint.set(0xffffff));
      this.customerIndex.set(n.id, i);
    });
    this.beacons = beacons;
    this.structures = new Map();
    for (const node of data.nodes) {
      if (customers.includes(node)) continue;
      const kind = STRUCTURES[node.kind] ? node.kind : "facility";
      const color = { warehouse: 0x2f7cff, supplier: 0x8d7bff, facility: 0x3fa7c9 }[kind];
      const mesh = new THREE.Mesh(STRUCTURES[kind](), this.metal(color, 0.34));
      mesh.position.copy(this.at(node));
      mesh.scale.setScalar(city ? 1 : 1.7);
      mesh.castShadow = true;
      mesh.userData.node = node.id;
      mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, 25),
        new THREE.LineBasicMaterial({ color: 0x9be8ff, transparent: true, opacity: 0.55 })));
      const tag = document.createElement("div");
      tag.className = "map-label";
      tag.textContent = node.label;
      const label = new CSS2DObject(tag);
      label.position.set(0, 2.2, 0);
      mesh.add(label);
      this.root.add(mesh);
      this.structures.set(node.id, mesh);
    }

    this.gaugeBars = new Map();
    this.capacity = 700; // one instanced mesh each for vehicles and shipments
    this.fleet = this.instanced(truck(), this.metal(0xffffff, 0.0, { emissive: 0x2a6f99, emissiveIntensity: 0.55 }), this.capacity);
    this.cargo = this.instanced(new THREE.OctahedronGeometry(0.42), this.metal(0xffc46b, 0.75), this.capacity);
    this.fleet.count = this.cargo.count = 0;
    this.fleetIds = [];
    this.cargoIds = [];
    const scale = city ? 1 : 1.6;
    this.agentScale = scale;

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

    this.reveal = animate && window.gsap ? 0 : 1;
    if (this.reveal === 0) {
      this.root.scale.set(1, 0.02, 1);
      window.gsap.to(this.root.scale, { y: 1, duration: 1.6, ease: "power3.out", onComplete: () => { this.reveal = 1; } });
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
    const towers = this.instanced(box(1, 1, 1, 0, 0.5), new THREE.MeshStandardMaterial({ color: 0x0d2038, metalness: 0.85,
      roughness: 0.3, emissive: 0x0b2c52, emissiveIntensity: 0.5, transparent: true, opacity: 0.88 }), spots.length);
    const crowns = this.instanced(box(1, 0.035, 1), new THREE.MeshBasicMaterial({ color: 0x2f9fd8, transparent: true,
      opacity: 0.55 }), spots.length, false);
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
      new THREE.Float32BufferAttribute(points, 3)), new THREE.LineBasicMaterial({ color: 0x1d4f80, transparent: true, opacity: 0.6 })));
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
      const to = this.at(a, a.kind === "shipment" ? 1.05 : 0.05);
      let item = this.agents.get(a.id);
      if (!item) this.agents.set(a.id, (item = { from: to.clone(), to: to.clone(), position: to.clone(), heading: 0,
        color: BODY[this.agents.size % BODY.length] }));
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
    for (const [key, index] of this.edgeIndex) this.roads.setColorAt(index, load.has(key) ? tint.set(roadColor(load.get(key))) : IDLE_ROAD);
    if (this.roads.instanceColor) this.roads.instanceColor.needsUpdate = true;

    for (const g of state.gauges) {
      const node = this.nodes.get(g.node);
      if (!node) continue;
      let bar = this.gaugeBars.get(g.label);
      if (!bar) {
        bar = new THREE.Mesh(box(0.35, 1, 0.35, 0, 0.5), this.metal(0x59e0a8, 0.65, { transparent: true, opacity: 0.85 }));
        const slot = [...this.gaugeBars.values()].filter((b) => b.userData.node === g.node).length;
        bar.position.copy(this.at(node));
        bar.position.x += 2.4 + slot * 0.6;
        bar.userData.node = g.node;
        this.root.add(bar);
        this.gaugeBars.set(g.label, bar);
      }
      const level = Math.max(0.02, Math.min(1, g.value / g.max));
      bar.scale.y = level * 5;
      const color = level >= 0.9 ? 0xffb347 : level <= 0.05 && g.label === "Inventory" ? 0xff5d62 : 0x59e0a8;
      bar.material.color.set(color);
      bar.material.emissive.set(color);
    }
    // delivered / late customers and fresh trouble at structures, from server events
    if (this.beacons.count) {
      for (const i of this.customerIndex.values()) this.beacons.setColorAt(i, tint.set(0xffffff));
      for (const e of state.events) {
        const i = this.customerIndex.get(e.node);
        if (i !== undefined && e.level !== "info") this.beacons.setColorAt(i, tint.set(0xff8a30));
      }
      if (this.beacons.instanceColor) this.beacons.instanceColor.needsUpdate = true;
    }
    const alarmed = new Map(state.events.filter((e) => e.level !== "info" && state.t - e.t < state.duration / 40)
      .map((e) => [e.node, e.level]));
    for (const [id, mesh] of this.structures) {
      mesh.userData.base ??= mesh.material.emissive.getHex();
      const level = alarmed.get(id);
      mesh.material.emissive.setHex(level ? (level === "bad" ? 0xff3344 : 0xff9a2a) : mesh.userData.base);
      mesh.material.emissiveIntensity = level ? 0.9 : 0.34;
    }
    const weather = this.data.changes.filter((c) => c.type === "weather" && c.t <= state.t).at(-1)?.value ?? 0;
    this.rain.visible = weather > 0;
    this.rain.material.opacity = 0.15 + 0.45 * weather;
  }

  tick(dt, now) {
    if (!this.data) return;
    let vehicles = 0, shipments = 0;
    this.fleetIds.length = this.cargoIds.length = 0;
    for (const [id, item] of this.agents) {
      const f = Math.min(1, (now - item.since) / FRAME);
      item.position.lerpVectors(item.from, item.to, f);
      const cargo = item.info.kind === "shipment";
      const mesh = cargo ? this.cargo : this.fleet;
      const index = cargo ? shipments : vehicles;
      if (index >= this.capacity) continue;
      dummy.position.copy(item.position);
      dummy.rotation.set(0, cargo ? now : item.heading, 0);
      dummy.scale.setScalar(this.agentScale);
      dummy.updateMatrix();
      mesh.setMatrixAt(index, dummy.matrix);
      mesh.setColorAt(index, tint.set(item.info.down ? 0xff5d62 : cargo ? 0xffffff : item.color));
      (cargo ? this.cargoIds : this.fleetIds)[index] = id;
      cargo ? shipments++ : vehicles++;
    }
    for (const [mesh, total] of [[this.fleet, vehicles], [this.cargo, shipments]]) {
      mesh.count = total;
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
    this.raycaster.setFromCamera(this.pointer, this.chamber.camera);
    let id = null;
    for (const [mesh, ids] of [[this.fleet, this.fleetIds], [this.cargo, this.cargoIds]]) {
      const hit = mesh.count ? this.raycaster.intersectObject(mesh, false)[0] : null;
      if (hit) { id = ids[hit.instanceId]; break; }
    }
    const item = id && this.agents.get(id);
    this.tip.visible = Boolean(item);
    this.route.visible = false;
    if (!item) return;
    const a = item.info;
    this.tip.position.copy(item.position).add(new THREE.Vector3(0, 2.2, 0));
    this.tip.element.textContent = [id, a.status, a.speed !== null ? `${a.speed.toFixed(0)} km/h` : null,
      `Position x ${a.x.toFixed(1)}, y ${a.y.toFixed(1)}`, a.moving ? `Delay factor ${a.congestion.toFixed(2)}x` : null]
      .filter(Boolean).join("\n");
    if (a.road) {
      this.route.geometry.dispose();
      this.route.geometry = new THREE.BufferGeometry().setFromPoints(a.road.map((n) => this.at(this.nodes.get(n), 0.3)));
      this.route.visible = true;
    }
  }
}
