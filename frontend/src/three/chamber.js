// The holodeck room: metallic shell, illuminated grids, central projection table, atmosphere and render loop.
import gsap from "gsap";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CSS2DRenderer } from "three/addons/renderers/CSS2DRenderer.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

export const QUALITY = {
  low: { pixelRatio: 1, bloom: false, shadows: false, particles: 0, buildings: 0.3 },
  medium: { pixelRatio: 1.5, bloom: true, shadows: false, particles: 500, buildings: 0.75 },
  high: { pixelRatio: 2, bloom: true, shadows: true, particles: 1400, buildings: 1 },
};
// Scenery stays neutral and quiet so that vehicles, traffic and labels are what stand out.
export const THEMES = {
  dark: { bg: 0x0e1116, fog: 0.0036, wall: 0x15191f, metalness: 0.75, grid: 0x3a4658, floorGrid: 0x4a5a70, gridBoost: 1,
    blending: THREE.NormalBlending, glow: 0x3ee6ff, seam: 0x2a8fa6, base: 0x232a35, deck: 0x12161d, env: 0.2,
    hemi: 1.35, sun: 1.7, lamps: 0.12, bloom: 0.16, dust: 0x8a97ab, beam: 0,
    idleRoad: 0x66748c, tower: 0x3d4759, towerGlow: 0x000000, crown: 0x66748c, street: 0x2f3947,
    road: [0x35e08a, 0xff8a1f, 0xff3b52], tone: 1, deckLift: 0x000000 },
  light: { bg: 0xf2f4f7, fog: 0.003, wall: 0xf4f6f9, metalness: 0.05, grid: 0xc2cbd9, floorGrid: 0xb4bfd0, gridBoost: 2.2,
    blending: THREE.NormalBlending, glow: 0x0a56d1, seam: 0xb9c6dc, base: 0xc5cedc, deck: 0xffffff, env: 0.25,
    hemi: 1.55, sun: 1.05, lamps: 0, bloom: 0, dust: 0xaab4c4, beam: 0,
    idleRoad: 0x8792a6, tower: 0xdfe4ec, towerGlow: 0x000000, crown: 0xc3ccda, street: 0xd3d9e4,
    road: [0x078a4c, 0xd56a00, 0xc8102e], tone: 0.7, deckLift: 0x7d848f }, // tone darkens topic colours so they hold up on white
};
const ROOM = { w: 150, h: 56, d: 150, floor: -9 };

export class Chamber {
  constructor(container, quality = "medium", theme = "dark") {
    this.theme = THEMES[theme] ?? THEMES.dark;
    this.container = container;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.labels = new CSS2DRenderer();
    Object.assign(this.labels.domElement.style, { position: "absolute", inset: "0", pointerEvents: "none" });
    container.append(this.renderer.domElement, this.labels.domElement);

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x01040a);
    this.scene.fog = new THREE.FogExp2(0x02081a, 0.0052);
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.22; // soft reflections on the metal shell
    this.camera = new THREE.PerspectiveCamera(40, 1, 0.5, 600);
    this.camera.position.set(0, 40, 54);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    // orbit and zoom only, within limits: the world can never be dragged out of sight
    Object.assign(this.controls, { enableDamping: true, enablePan: false, minPolarAngle: 0.25, maxPolarAngle: 1.12,
      minDistance: 34, maxDistance: 82 });
    this.controls.target.set(0, -5, 4);

    this.lights = new THREE.Group();
    this.hemi = new THREE.HemisphereLight(0xcfe8ff, 0x1a2c4a, 0.9);
    this.lights.add(this.hemi);
    this.sun = new THREE.DirectionalLight(0xcfe8ff, 1.5);
    this.sun.position.set(18, 38, 14);
    this.sun.shadow.mapSize.set(1024, 1024);
    Object.assign(this.sun.shadow.camera, { left: -28, right: 28, top: 28, bottom: -28, far: 100 });
    this.lights.add(this.sun);
    for (const [x, z, color] of [[-55, -55, 0x1f6dff], [55, -55, 0x26d6ff], [0, 60, 0x1747aa]]) {
      const lamp = new THREE.PointLight(color, 900, 130, 1.8);
      lamp.position.set(x, 14, z);
      lamp.userData.lamp = true;
      this.lights.add(lamp);
    }
    this.scene.add(this.lights);

    this.grids = [];
    this.glows = [];
    this.buildShell();
    this.buildTable();
    this.world = new THREE.Group();
    this.scene.add(this.world);
    this.home = { position: new THREE.Vector3(0, 40, 54), target: new THREE.Vector3(0, -5, 4) };
    this.dust = null;
    this.tickers = new Set();

    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.42, 0.5, 0.78);
    this.composer.addPass(this.bloom);
    this.composer.addPass(new OutputPass());

    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(container);
    this.renderer.domElement.addEventListener("dblclick", () => this.resetView());
    this.setQuality(quality);
    this.setTheme(theme);
    let last = performance.now();
    this.renderer.setAnimationLoop((now) => {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      for (const tick of this.tickers) tick(dt, now / 1000);
      if (this.dust) this.dust.rotation.y += dt * 0.008;
      this.controls.update();
      if (QUALITY[this.quality].bloom && this.theme.bloom) this.composer.render();
      else this.renderer.render(this.scene, this.camera);
      this.labels.render(this.scene, this.camera);
    });
  }

  buildShell() {
    const metal = new THREE.MeshStandardMaterial({ color: 0x080c14, metalness: 0.92, roughness: 0.34, side: THREE.FrontSide });
    const { w, h, d, floor } = ROOM;
    // each surface: position, rotation, size; planes face inwards
    const surfaces = [
      [[0, floor, 0], [-Math.PI / 2, 0, 0], [w, d]], [[0, floor + h, 0], [Math.PI / 2, 0, 0], [w, d]],
      [[0, floor + h / 2, -d / 2], [0, 0, 0], [w, h]], [[0, floor + h / 2, d / 2], [0, Math.PI, 0], [w, h]],
      [[-w / 2, floor + h / 2, 0], [0, Math.PI / 2, 0], [d, h]], [[w / 2, floor + h / 2, 0], [0, -Math.PI / 2, 0], [d, h]],
    ];
    surfaces.forEach(([position, rotation, [sw, sh]], index) => {
      const panel = new THREE.Mesh(new THREE.PlaneGeometry(sw, sh), metal);
      panel.position.set(...position);
      panel.rotation.set(...rotation);
      panel.receiveShadow = true;
      this.metalMaterial = metal;
      const points = [], step = 7.5;
      for (let x = -sw / 2; x <= sw / 2 + 0.1; x += step) points.push(x, -sh / 2, 0.06, x, sh / 2, 0.06);
      for (let y = -sh / 2; y <= sh / 2 + 0.1; y += step) points.push(-sw / 2, y, 0.06, sw / 2, y, 0.06);
      const geometry = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
      const material = new THREE.LineBasicMaterial({ color: index === 0 ? 0x2aa9e0 : 0x1c63b8, transparent: true,
        opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
      material.userData.target = index === 0 ? 0.34 : index === 1 ? 0.12 : 0.22;
      panel.add(new THREE.LineSegments(geometry, material));
      material.userData.floor = index === 0;
      this.grids.push(material);
      this.scene.add(panel);
    });
    // vertical light seams in the walls
    const strip = new THREE.BoxGeometry(0.35, h * 0.8, 0.35);
    for (let i = -3; i <= 3; i++) {
      for (const [x, z] of [[i * 20, -d / 2 + 0.4], [-w / 2 + 0.4, i * 20], [w / 2 - 0.4, i * 20]]) {
        const material = new THREE.MeshBasicMaterial({ color: 0x1d8fd6, transparent: true, opacity: 0 });
        material.userData.target = 0.5;
        const seam = new THREE.Mesh(strip, material);
        seam.position.set(x, floor + h * 0.42, z);
        this.scene.add(seam);
        material.userData.role = "seam";
        this.glows.push(material);
      }
    }
  }

  buildTable() {
    const table = new THREE.Group();
    const dark = new THREE.MeshStandardMaterial({ color: 0x0a1424, metalness: 0.85, roughness: 0.28 });
    const base = new THREE.Mesh(new THREE.CylinderGeometry(31, 26, 3, 64), dark);
    base.position.y = -2;
    const pillar = new THREE.Mesh(new THREE.CylinderGeometry(13, 17, 6, 48), dark);
    pillar.position.y = -6.2;
    const deck = new THREE.Mesh(new THREE.CylinderGeometry(30.4, 30.4, 0.3, 64),
      new THREE.MeshStandardMaterial({ color: 0x050d1b, metalness: 0.7, roughness: 0.5 }));
    deck.position.y = -0.4;
    deck.receiveShadow = true;
    this.tableBase = dark;
    this.tableDeck = deck.material;
    table.add(base, pillar, deck);
    for (const [radius, y, target] of [[30.8, -0.2, 0.95], [27, -3.6, 0.55], [15, -8.6, 0.7]]) {
      const material = new THREE.MeshBasicMaterial({ color: 0x49d6ff, transparent: true, opacity: 0 });
      material.userData.target = target;
      const ring = new THREE.Mesh(new THREE.TorusGeometry(radius, 0.12, 8, 128), material);
      ring.rotation.x = Math.PI / 2;
      ring.position.y = y;
      table.add(ring);
      material.userData.role = "ring";
      this.glows.push(material);
    }
    // soft projection volume above the table
    const volume = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
      uniforms: { strength: { value: 0 } },
      vertexShader: "varying float h; void main(){ h = uv.y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }",
      fragmentShader: "uniform float strength; varying float h; void main(){ gl_FragColor = vec4(0.12,0.55,0.95, pow(1.0-h,2.6)*0.13*strength); }",
    });
    const beam = new THREE.Mesh(new THREE.CylinderGeometry(30.4, 30.4, 13, 64, 1, true), volume);
    beam.position.y = 6.1;
    table.add(beam);
    this.beam = volume.uniforms.strength;
    this.beamMesh = beam;
    this.scene.add(table);
  }

  /** Choose the default view so a topic's contents fill the screen above the controls. null = whole table. */
  frameContent(box) {
    if (!box) this.home = { position: new THREE.Vector3(0, 40, 54), target: new THREE.Vector3(0, -5, 4) };
    else {
      const width = box.max.x - box.min.x, depth = box.max.z - box.min.z;
      // on wide screens the live readout occupies a column on the left: fit into what is left, kept centred
      const { clientWidth: w = 1, clientHeight: h = 1 } = this.container;
      const aspect = Math.max(w > 900 ? (w - 2 * 275) / h : w / h, 0.4);
      const distance = THREE.MathUtils.clamp(Math.max((width * 1.4) / aspect, depth * 1.75, (box.max.y + depth * 0.5) * 2.4), 34, 80);
      // aim in front of the contents: that lifts them clear of the console at the bottom
      const target = new THREE.Vector3((box.min.x + box.max.x) / 2, 0, (box.min.z + box.max.z) / 2 + distance * 0.1);
      this.home = { target, position: new THREE.Vector3(0, 0.66, 0.75).normalize().multiplyScalar(distance).add(target) };
    }
    this.resetView();
  }

  resetView() {
    this.controls.enableDamping = false;
    this.controls.update(); // spends any leftover drag or zoom momentum before repositioning
    this.camera.position.copy(this.home.position);
    this.controls.target.copy(this.home.target);
    this.controls.update();
    this.controls.enableDamping = true;
  }

  setTheme(name) {
    const t = (this.theme = THEMES[name] ?? THEMES.dark);
    // film tone mapping suits the dark chamber but bleaches colours in the light one
    this.renderer.toneMapping = t.bloom ? THREE.ACESFilmicToneMapping : THREE.NoToneMapping;
    this.scene.traverse((o) => { if (o.material) o.material.needsUpdate = true; });
    this.scene.background.set(t.bg);
    this.scene.fog.color.set(t.bg);
    this.scene.fog.density = t.fog;
    this.scene.environmentIntensity = t.env;
    this.metalMaterial.color.set(t.wall);
    this.metalMaterial.metalness = t.metalness;
    this.tableBase.color.set(t.base);
    this.tableDeck.color.set(t.deck);
    this.tableDeck.emissive.set(t.deckLift); // lights alone leave a white floor looking grey
    this.hemi.intensity = t.hemi;
    this.sun.intensity = t.sun;
    for (const light of this.lights.children) if (light.userData.lamp) light.intensity = 900 * t.lamps;
    for (const m of this.grids) {
      m.color.set(m.userData.floor ? t.floorGrid : t.grid);
      m.blending = t.blending;
      m.userData.base ??= m.userData.target;
      m.userData.target = Math.min(0.8, m.userData.base * t.gridBoost * 1.15);
      if (m.opacity > 0) m.opacity = m.userData.target;
      m.needsUpdate = true;
    }
    for (const m of this.glows) m.color.set(m.userData.role === "seam" ? t.seam : t.glow);
    this.beamMesh.visible = t.beam > 0;
    this.bloom.strength = t.bloom;
    if (this.dust) this.dust.material.color.set(t.dust);
  }

  dispose() {
    this.renderer.setAnimationLoop(null);
    this.observer.disconnect();
    this.controls.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
    this.container.replaceChildren();
  }

  setQuality(name) {
    this.quality = QUALITY[name] ? name : "medium";
    const q = QUALITY[this.quality];
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, q.pixelRatio));
    this.composer?.setPixelRatio(Math.min(devicePixelRatio, q.pixelRatio));
    this.renderer.shadowMap.enabled = q.shadows;
    this.sun.castShadow = q.shadows;
    this.scene.traverse((o) => { if (o.material) o.material.needsUpdate = true; });
    if (this.dust) { this.scene.remove(this.dust); this.dust.geometry.dispose(); this.dust.material.dispose(); this.dust = null; }
    if (q.particles) {
      const positions = new Float32Array(q.particles * 3);
      for (let i = 0; i < q.particles; i++) positions.set(
        [(Math.random() - 0.5) * 100, Math.random() * 34 - 7, (Math.random() - 0.5) * 100], i * 3);
      this.dust = new THREE.Points(new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(positions, 3)),
        new THREE.PointsMaterial({ color: 0x63c8ff, size: 0.14, transparent: true, opacity: 0.45, depthWrite: false,
          blending: THREE.AdditiveBlending }));
      this.dust.material.color.set(this.theme.dust);
      this.dust.material.blending = this.theme.blending;
      this.scene.add(this.dust);
    }
    this.resize();
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.container;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    this.composer?.setSize(w, h);
    this.labels.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.fov = w < h ? 62 : 40;
    this.camera.updateProjectionMatrix();
  }

  /** Cinematic power-up. Returns the GSAP timeline so the intro can be skipped. */
  activate(instant) {
    const finish = () => {
      for (const m of [...this.grids, ...this.glows]) m.opacity = m.userData.target;
      this.beam.value = 1;
    };
    if (instant) { finish(); return null; }
    this.camera.position.set(0, 22, 64);
    const timeline = gsap.timeline();
    this.grids.forEach((m, k) => timeline.to(m, { opacity: m.userData.target, duration: 0.4, ease: "power2.out" }, 0.1 + k * 0.07));
    timeline.to(this.glows, { opacity: (k, m) => m.userData.target, duration: 0.3, stagger: 0.015 }, 0.45)
      .to(this.beam, { value: 1, duration: 0.5 }, 0.8)
      .to(this.camera.position, { y: 40, z: 54, duration: 1.4, ease: "power2.out" }, 0);
    return timeline;
  }
}
