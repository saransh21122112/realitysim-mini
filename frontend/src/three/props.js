// Reusable 3D pieces that topics combine into their own layout. They only draw numbers sent by the server.
// Large quantities are scaled ("1 box = 20"), and every piece states its scale and exact value.
import * as THREE from "three";

const dummy = new THREE.Object3D();

/** 1, 2, 5, 10, 20, 50 ... the smallest "nice" amount per item that fits `maximum` into `slots` items. */
export function perItem(maximum, slots) {
  const raw = Math.max(1, maximum / slots);
  const power = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].find((m) => m * power >= raw) * power;
}

/** Splits `cells` among parts in proportion to their values (largest remainder, so the total is exact). */
export function shares(values, total, cells) {
  const raw = values.map((v) => (Math.max(0, v) / Math.max(total, 1)) * cells);
  const out = raw.map(Math.floor);
  let left = Math.min(cells, Math.round(raw.reduce((a, b) => a + b, 0))) - out.reduce((a, b) => a + b, 0);
  raw.map((v, i) => [v - out[i], i]).sort((a, b) => b[0] - a[0]).forEach(([, i]) => { if (left > 0) { out[i] += 1; left -= 1; } });
  return out;
}

const figure = () => {
  const body = new THREE.CylinderGeometry(0.16, 0.24, 0.6, 8).translate(0, 0.32, 0).toNonIndexed();
  const head = new THREE.SphereGeometry(0.18, 8, 6).translate(0, 0.82, 0).toNonIndexed();
  const geometry = new THREE.BufferGeometry();
  for (const name of ["position", "normal"]) {
    geometry.setAttribute(name, new THREE.Float32BufferAttribute(
      [...body.attributes[name].array, ...head.attributes[name].array], 3));
  }
  return geometry;
};

/**
 * Builders get `kit` from the world: { piece, origin: Vector3, sizes, theme, instanced(geometry, count), solid(color),
 * mesh(geometry, material), label(position) -> element }. Each returns update(gaugesByLabel).
 */
export const PROPS = {
  racks(kit) {
    const columns = 8, levels = 4, rows = 2, cells = columns * levels * rows;
    const boxes = kit.instanced(new THREE.BoxGeometry(0.62, 0.5, 0.62), cells);
    const frame = [];
    for (let r = 0; r < rows; r++) {
      const z = r * 1.7 - 0.85;
      for (let c = 0; c <= columns; c += 2) frame.push(c * 0.8 - 3.2, 0, z, c * 0.8 - 3.2, levels * 0.68, z);
      for (let l = 0; l <= levels; l++) frame.push(-3.2, l * 0.68, z, 3.2, l * 0.68, z);
    }
    kit.lines(frame);
    let n = 0;
    for (let l = 0; l < levels; l++) for (let c = 0; c < columns; c++) for (let r = 0; r < rows; r++) {
      kit.place(boxes, n++, c * 0.8 - 2.8, l * 0.68 + 0.3, r * 1.7 - 0.85, kit.piece.color);
    }
    const text = kit.label(0, levels * 0.68 + 0.9, 0);
    return (gauges) => {
      const g = gauges.get(kit.piece.gauge);
      if (!g) return;
      const per = perItem(g.max, cells);
      boxes.count = Math.min(cells, Math.ceil(g.value / per - 1e-9)); // boxes fill from the bottom shelf up
      text(`${kit.piece.label}: ${Math.round(g.value).toLocaleString()} of ${Math.round(g.max).toLocaleString()}\n1 ${kit.piece.unit} = ${per.toLocaleString()}`);
    };
  },

  line(kit) {
    const columns = 12, capacity = 48;
    const person = kit.piece.shape === "person";
    const items = kit.instanced(person ? figure() : new THREE.BoxGeometry(0.5, 0.5, 0.5), capacity);
    for (let i = 0; i < capacity; i++) { // a serpentine queue: front at the right
      const row = Math.floor(i / columns), column = i % columns;
      const x = (row % 2 ? column : columns - 1 - column) * 0.68 - 3.74;
      kit.place(items, i, x, person ? 0 : 0.28, row * 0.8, kit.piece.color);
    }
    kit.pad(8.4, 3.4, 0, 1.2);
    const text = kit.label(0, 1.9, 0);
    return (gauges) => {
      const g = gauges.get(kit.piece.gauge);
      if (!g) return;
      const per = perItem(g.max, capacity);
      const wanted = Math.ceil(g.value / per - 1e-9);
      items.count = Math.max(0, Math.min(capacity, wanted));
      text(`${kit.piece.label}: ${Math.round(g.value).toLocaleString()}${wanted > capacity ? " (more than shown)" : ""}\n1 figure = ${per.toLocaleString()} ${kit.piece.unit}${per > 1 ? "s" : ""}`);
    };
  },

  slots(kit) {
    const stations = Math.max(1, Math.round(kit.sizes[kit.piece.capacity] ?? 1));
    const per = perItem(stations, 40);
    const shown = Math.ceil(stations / per);
    const columns = Math.min(shown, Math.max(4, Math.ceil(Math.sqrt(shown * 2))));
    const pads = kit.instanced(new THREE.BoxGeometry(0.95, 0.16, 0.95), shown);
    const busy = kit.instanced(new THREE.BoxGeometry(0.6, 0.7, 0.6), shown);
    const spots = [];
    for (let i = 0; i < shown; i++) {
      const x = (i % columns) * 1.2 - (columns - 1) * 0.6, z = Math.floor(i / columns) * 1.2;
      spots.push([x, z]);
      kit.place(pads, i, x, 0.1, z, kit.theme.idleRoad);
      kit.place(busy, i, x, 0.55, z, kit.piece.color);
    }
    const text = kit.label(0, 2, 0);
    return (gauges) => {
      const g = gauges.get(kit.piece.gauge);
      if (!g) return;
      const occupied = Math.min(shown, Math.ceil(g.value / per - 1e-9));
      busy.count = Math.max(0, occupied); // stations fill in order; empty ones keep their grey pad
      const over = g.value > stations + 0.5;
      for (let i = 0; i < shown; i++) kit.paint(busy, i, over ? kit.theme.road[2] : kit.piece.color);
      text(`${kit.piece.label}: ${Math.round(Math.min(g.value, stations))} of ${stations} in use${over ? `\nOVER CAPACITY: ${Math.round(g.value - stations)} more needed` : ""}${per > 1 ? `\n1 ${kit.piece.unit} shown = ${per}` : ""}`);
    };
  },

  crowd(kit) {
    const columns = 25, rows = 16, cells = columns * rows;
    const people = kit.instanced(figure(), cells);
    for (let i = 0; i < cells; i++) kit.place(people, i, (i % columns) * 0.55 - 6.6, 0, Math.floor(i / columns) * 0.62 - 4.6, kit.piece.rest.color);
    const total = Math.max(1, kit.sizes[kit.piece.total] ?? 1);
    const text = kit.label(0, 2.4, -4.6);
    return (gauges) => {
      const values = kit.piece.groups.map((x) => gauges.get(x.gauge)?.value ?? 0);
      const rest = Math.max(0, total - values.reduce((a, b) => a + b, 0));
      const counts = shares([...values, rest], total, cells);
      // a group that exists but rounds to nothing still gets one figure, taken from the largest group
      [...values, rest].forEach((v, i) => {
        if (v >= 0.5 && counts[i] === 0) { counts[counts.indexOf(Math.max(...counts))] -= 1; counts[i] = 1; }
      });
      const colors = [...kit.piece.groups.map((x) => x.color), kit.piece.rest.color];
      let n = 0;
      counts.forEach((c, group) => { for (let k = 0; k < c && n < cells; k++) kit.paint(people, n++, colors[group]); });
      people.count = n;
      const names = [...kit.piece.groups.map((x) => x.label), kit.piece.rest.label];
      text(`${kit.piece.label}: ${Math.round(total).toLocaleString()} (1 figure ≈ ${Math.max(1, Math.round(total / cells)).toLocaleString()})\n${
        [...values, rest].map((v, i) => `${names[i]}: ${Math.round(v).toLocaleString()}`).join("   ")}`);
    };
  },
};

/** The helpers a builder uses, bound to one piece at one place in the world. */
export function makeKit({ piece, origin, sizes, theme, world }) {
  return {
    piece, sizes, theme,
    instanced(geometry, count) {
      const mesh = world.instanced(geometry, world.metal(0xffffff, 0, { emissive: 0xffffff, emissiveIntensity: 0.06 }), count);
      mesh.count = count;
      return mesh;
    },
    place(mesh, i, x, y, z, color) {
      dummy.position.set(origin.x + x, y, origin.z + z);
      dummy.rotation.set(0, 0, 0);
      dummy.scale.setScalar(1);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
      this.paint(mesh, i, color);
    },
    paint(mesh, i, color) {
      mesh.setColorAt(i, world.paint(color));
      mesh.instanceColor.needsUpdate = true;
    },
    pad(width, depth, x, z) {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(width, 0.04, depth),
        new THREE.MeshBasicMaterial({ color: theme.idleRoad, transparent: true, opacity: 0.22 }));
      mesh.position.set(origin.x + x, 0.03, origin.z + z);
      world.root.add(mesh);
    },
    lines(points) {
      const shifted = points.map((v, i) => v + (i % 3 === 0 ? origin.x : i % 3 === 2 ? origin.z : 0));
      world.root.add(new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(shifted, 3)),
        new THREE.LineBasicMaterial({ color: theme.tone < 1 ? 0x42526b : 0x8fa4c4 })));
    },
    label(x, y, z) {
      const tag = world.addLabel(world.root, "", 0);
      tag.element.classList.add("piece-label");
      tag.position.set(origin.x + x, y, origin.z + z);
      let last = "";
      return (text) => { if (text !== last) { last = text; tag.element.textContent = text; } };
    },
  };
}
