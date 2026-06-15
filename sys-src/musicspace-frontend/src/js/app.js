import * as THREE from "three";

import { BASE_ZOOM, DATA_DIR, SPREAD_PER_LEVEL } from "./config.js";
import { bindControls } from "./controls.js";
import { TileManager } from "./tile-manager.js";
import { json } from "./utils.js";
import { Viewport } from "./viewport.js";

async function init() {
  const el = {
    map: document.getElementById("map"),
    loading: document.getElementById("loading"),
    label: document.getElementById("label"),
  };

  const manifest = await json(`${DATA_DIR}/manifest.json`);

  const grid = {
    size: manifest.atlas.size,
    cell: manifest.atlas.cell,
    perRow: manifest.atlas.cells_per_row,
    perAtlas: manifest.atlas.cells_per_atlas,
  };

  const uniforms = {
    uSpread: { value: 1 },
    uHalf: { value: new THREE.Vector2() },
  };

  const scene = new THREE.Scene();

  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  el.map.appendChild(renderer.domElement);

  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, -1000, 1000);
  camera.position.z = 10;

  const maxZoom = Math.max(
    BASE_ZOOM * 2,
    SPREAD_PER_LEVEL ** ((manifest.max_z ?? 0) + 1.5),
  );

  const viewport = new Viewport(
    el.map,
    camera,
    uniforms,
    manifest.bounds,
    maxZoom,
  );

  const tiles = new TileManager({
    scene,
    manifest,
    grid,
    viewport,
    uniforms,
  });

  viewport.resize(renderer);
  tiles.refresh();

  window.addEventListener("resize", () => {
    viewport.resize(renderer);
    tiles.refresh();
  });

  bindControls({
    canvas: renderer.domElement,
    mapEl: el.map,
    labelEl: el.label,
    viewport,
    tiles,
  });

  renderer.setAnimationLoop(() => renderer.render(scene, camera));

  el.loading.style.display = "none";
}

init().catch((err) => {
  console.error(err);

  const loading = document.getElementById("loading");
  if (loading) loading.textContent = `Failed to load: ${err.message}`;
});