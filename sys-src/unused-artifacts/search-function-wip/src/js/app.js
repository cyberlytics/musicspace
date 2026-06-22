import * as THREE from "three";

import { DATA_DIR, MIN_ZOOM, SERVICE_KEY, SPREAD_PER_LEVEL } from "./config.js";
import { bindControls } from "./controls.js";
import { TileManager } from "./tile-manager.js";
import { json } from "./utils.js";
import { Viewport } from "./viewport.js";

function setupWelcome() {
  const overlay = document.getElementById("welcome");
  if (!overlay) return { show: () => {}, isOpen: () => false };

  const show = () => overlay.classList.remove("hidden");
  const hide = () => overlay.classList.add("hidden");

  // Already chose a service before -> skip the overlay this time.
  if (localStorage.getItem(SERVICE_KEY)) hide();
  else show();

  overlay.querySelectorAll("[data-service]").forEach((btn) => {
    btn.addEventListener("click", () => {
      localStorage.setItem(SERVICE_KEY, btn.dataset.service);
      hide();
    });
  });

  return { show, isOpen: () => !overlay.classList.contains("hidden") };
}

function bindEscape(viewport, tiles, welcome) {
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || welcome.isOpen()) return;

    if (viewport.isAtInitial()) {
      welcome.show();
    } else {
      viewport.reset();
      tiles.schedule(0);
    }
  });
}

async function init() {
  const el = {
    map: document.getElementById("map"),
    loading: document.getElementById("loading"),
    label: document.getElementById("label"),
  };

  const welcome = setupWelcome();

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
    MIN_ZOOM * 2,
    2 ** ((manifest.max_z ?? 0) + 1.5),
  );

  const viewport = new Viewport(
    el.map,
    camera,
    uniforms,
    manifest.bounds,
    maxZoom,
  );
  
  window.mapViewport = viewport;

  const tiles = new TileManager({
    scene,
    manifest,
    grid,
    viewport,
    uniforms,
    renderer,
  });

  // On-demand rendering: only draw a frame when viewport or tiles change.
  let renderPending = true;
  const requestRender = () => {
    renderPending = true;
  };
  viewport.onChange = requestRender;
  tiles.onChange = requestRender;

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

  bindEscape(viewport, tiles, welcome);

  renderer.setAnimationLoop(() => {
    if (!renderPending) return;
    renderPending = false;
    renderer.render(scene, camera);
  });

  el.loading.style.display = "none";
}

init().catch((err) => {
  console.error(err);

  const loading = document.getElementById("loading");
  if (loading) loading.textContent = `Failed to load: ${err.message}`;
});
