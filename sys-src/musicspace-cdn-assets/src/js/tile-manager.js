import * as THREE from "three";

import {
  ATLAS_DIR,
  DETAIL,
  SPREAD_PER_LEVEL,
  TILE_CACHE,
  TILE_DIR,
} from "./config.js";
import { json } from "./utils.js";

const VERT = `
attribute vec2 iCentre;
attribute vec2 iUv;
attribute float iDepth;

uniform float uSpread;
uniform vec2 uHalf;
uniform float uCellUV;

varying vec2 vUv;

void main() {
  vUv = iUv + uv * uCellUV;
  vec2 pos = iCentre * uSpread + position.xy * uHalf;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(pos, iDepth, 1.0);
}
`;

const FRAG = `
uniform sampler2D uMap;

varying vec2 vUv;

void main() {
  gl_FragColor = texture2D(uMap, vUv);
  #include <colorspace_fragment>
}
`;

const QUAD_POS = [-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0];
const QUAD_UV = [0, 0, 1, 0, 1, 1, 0, 1];
const QUAD_INDEX = [0, 1, 2, 0, 2, 3];

function overlaps(a, b) {
  return (
    a.minX <= b.maxX && a.maxX >= b.minX && a.minY <= b.maxY && a.maxY >= b.minY
  );
}

export class TileManager {
  constructor({ scene, manifest, grid, viewport, uniforms, renderer }) {
    this.scene = scene;
    this.manifest = manifest;
    this.grid = grid;
    this.viewport = viewport;
    this.uniforms = uniforms;
    this.renderer = renderer;

    this.tiles = new Map();
    this.atlases = new Map();
    this.atlasLoads = new Map();
    this.inflight = new Set();

    this.timer = null;
    this.textureLoader = new THREE.TextureLoader();

    this.maxPop = manifest.max_popularity;
    this.levelDepth = this.viewport.camera.far / (this.maxLevel + 2);
  }

  get maxLevel() {
    return this.manifest?.max_z ?? 0;
  }

  key(z, x, y) {
    return `${z}_${x}_${y}`;
  }

  targetLevel() {
    const spreadLod = Math.round(
      Math.log(this.viewport.spread) / Math.log(SPREAD_PER_LEVEL),
    );

    return Math.max(0, Math.min(DETAIL + spreadLod, this.maxLevel));
  }

  schedule(delay = 70) {
    clearTimeout(this.timer);

    this.timer = setTimeout(() => {
      this.timer = null;
      this.refresh();
    }, delay);
  }

  refresh() {
    const wanted = new Set();
    const vp = this.viewport.visibleBaseRect();
    const deepest = this.targetLevel();

    for (const t of this.manifest.tiles) {
      if (t.z > deepest) continue;
      if (!overlaps(this.viewport.tileRect(t.z, t.x, t.y), vp)) continue;

      const key = this.key(t.z, t.x, t.y);
      wanted.add(key);

      if (!this.tiles.has(key) && !this.inflight.has(key)) {
        this.loadTile(t.z, t.x, t.y);
      }
    }

    const now = performance.now();

    for (const [key, tile] of this.tiles) {
      const show = wanted.has(key);

      if (show) tile.lastSeen = now;

      tile.visible = show;
      for (const mesh of tile.meshes) {
        mesh.visible = show;
      }
    }

    this.evict(wanted);

    this.onChange?.();
  }

  async loadTile(z, x, y) {
    const key = this.key(z, x, y);
    this.inflight.add(key);

    try {
      const data = await json(`${TILE_DIR}/tile_${z}_${x}_${y}.json`);
      await Promise.all(data.atlases.map((id) => this.loadAtlas(id)));

      if (!this.tiles.has(key)) {
        this.tiles.set(key, this.buildTile(data));
      }
    } catch (err) {
      console.warn(`tile ${key}:`, err.message);
    } finally {
      this.inflight.delete(key);
      this.schedule(0);
    }
  }

  loadAtlas(atlasId) {
    if (this.atlases.has(atlasId)) {
      return Promise.resolve(this.atlases.get(atlasId));
    }

    if (this.atlasLoads.has(atlasId)) {
      return this.atlasLoads.get(atlasId);
    }

    const load = new Promise((resolve) => {
      this.textureLoader.load(
        `${ATLAS_DIR}/atlas_${atlasId}.webp`,
        (texture) => {
          texture.colorSpace = THREE.SRGBColorSpace;
          texture.flipY = true;
          texture.generateMipmaps = false;
          texture.minFilter = THREE.LinearFilter;
          texture.magFilter = THREE.LinearFilter;
          texture.wrapS = THREE.ClampToEdgeWrapping;
          texture.wrapT = THREE.ClampToEdgeWrapping;

          this.renderer.initTexture(texture);

          this.atlases.set(atlasId, texture);
          resolve(texture);
        },
        undefined,
        () => {
          console.warn(`atlas_${atlasId}.webp failed`);
          resolve(null);
        },
      );
    }).finally(() => {
      this.atlasLoads.delete(atlasId);
    });

    this.atlasLoads.set(atlasId, load);
    return load;
  }

  buildTile(data) {
    const cellUV = this.grid.cell / this.grid.size;
    const meshes = [];
    const points = [];

    for (const [atlasId, indices] of this.groupByAtlas(data)) {
      const built = this.buildMesh(data, atlasId, indices, cellUV);
      if (!built) continue;

      this.scene.add(built.mesh);
      meshes.push(built.mesh);
      points.push(...built.points);
    }

    return {
      meshes,
      points,
      z: data.z,
      lastSeen: performance.now(),
      visible: false,
    };
  }

  cellLayout(cell) {
    const atlas = Math.floor(cell / this.grid.perAtlas);
    const local = cell % this.grid.perAtlas;
    return {
      atlas,
      col: local % this.grid.perRow,
      row: Math.floor(local / this.grid.perRow),
    };
  }

  groupByAtlas(data) {
    const groups = new Map();

    for (let i = 0; i < data.id.length; i++) {
      const atlasId = this.cellLayout(data.cell[i]).atlas;

      if (!groups.has(atlasId)) groups.set(atlasId, []);
      groups.get(atlasId).push(i);
    }

    return groups;
  }

  buildMesh(data, atlasId, indices, cellUV) {
    const texture = this.atlases.get(atlasId);
    if (!texture) return null;

    const n = indices.length;
    const centres = new Float32Array(n * 2);
    const uvOffsets = new Float32Array(n * 2);
    const depths = new Float32Array(n);
    const points = [];

    indices.forEach((i, q) => {
      const cx = this.viewport.worldX(data.px[i]);
      const cy = this.viewport.worldY(data.py[i]);

      const { col, row } = this.cellLayout(data.cell[i]);

      const popNorm = Math.min(data.pop[i], this.maxPop) / (this.maxPop + 1);
      const depth = (this.maxLevel - data.z + popNorm) * this.levelDepth;

      centres[q * 2] = cx;
      centres[q * 2 + 1] = cy;
      uvOffsets[q * 2] = col * cellUV;
      uvOffsets[q * 2 + 1] = 1 - row * cellUV - cellUV;
      depths[q] = depth;

      points.push({
        id: data.id[i],
        appleId: data.apple?.[i] ?? "",
        name: data.name[i],
        artist: data.artist[i],
        extraArtists: data.extra?.[i] ?? 0,
        bx: cx,
        by: cy,
        depth,
      });
    });

    const geometry = new THREE.InstancedBufferGeometry();
    geometry.instanceCount = n;
    geometry.setIndex(
      new THREE.BufferAttribute(new Uint16Array(QUAD_INDEX), 1),
    );
    geometry.setAttribute(
      "position",
      new THREE.BufferAttribute(new Float32Array(QUAD_POS), 3),
    );
    geometry.setAttribute(
      "uv",
      new THREE.BufferAttribute(new Float32Array(QUAD_UV), 2),
    );
    geometry.setAttribute(
      "iCentre",
      new THREE.InstancedBufferAttribute(centres, 2),
    );
    geometry.setAttribute(
      "iUv",
      new THREE.InstancedBufferAttribute(uvOffsets, 2),
    );
    geometry.setAttribute(
      "iDepth",
      new THREE.InstancedBufferAttribute(depths, 1),
    );

    const material = new THREE.ShaderMaterial({
      uniforms: {
        uSpread: this.uniforms.uSpread,
        uHalf: this.uniforms.uHalf,
        uMap: { value: texture },
        uCellUV: { value: cellUV },
      },
      vertexShader: VERT,
      fragmentShader: FRAG,
      transparent: false,
      depthTest: true,
      depthWrite: true,
    });

    const mesh = new THREE.Mesh(geometry, material);
    mesh.frustumCulled = false;
    mesh.renderOrder = data.z;
    mesh.visible = false;
    mesh.userData.atlas = atlasId;

    return { mesh, points };
  }

  evict(wanted) {
    if (this.tiles.size <= TILE_CACHE) return;

    const victims = [...this.tiles.entries()]
      .filter(([key]) => !wanted.has(key))
      .sort((a, b) => a[1].lastSeen - b[1].lastSeen);

    let over = this.tiles.size - TILE_CACHE;

    for (const [key, tile] of victims) {
      if (over-- <= 0) break;

      for (const mesh of tile.meshes) {
        this.scene.remove(mesh);
        mesh.geometry.dispose();
        mesh.material.dispose();
      }

      this.tiles.delete(key);
    }

    this.disposeUnusedAtlases();
  }

  disposeUnusedAtlases() {
    const live = new Set();

    for (const tile of this.tiles.values()) {
      for (const mesh of tile.meshes) {
        live.add(mesh.userData.atlas);
      }
    }

    for (const [atlasId, texture] of this.atlases) {
      if (live.has(atlasId)) continue;

      texture.dispose();
      this.atlases.delete(atlasId);
    }
  }

  pick(px, py) {
    const { halfW, halfH } = this.viewport.halfExtents();
    const w = this.viewport.el.clientWidth;
    const h = this.viewport.el.clientHeight;
    const s = this.viewport.spread;

    const halfPxX = (this.uniforms.uHalf.value.x / halfW) * w * 0.5;
    const halfPxY = (this.uniforms.uHalf.value.y / halfH) * h * 0.5;

    let best = null;
    let bestDepth = -Infinity;

    for (const tile of this.tiles.values()) {
      if (!tile.visible) continue;

      for (const p of tile.points) {
        const sx = p.bx * s;
        const sy = p.by * s;

        const x = (((sx - this.viewport.x) / halfW) * 0.5 + 0.5) * w;
        const y = (1 - (((sy - this.viewport.y) / halfH) * 0.5 + 0.5)) * h;

        if (Math.abs(px - x) > halfPxX) continue;
        if (Math.abs(py - y) > halfPxY) continue;

        if (p.depth > bestDepth) {
          bestDepth = p.depth;
          best = { p, x, y };
        }
      }
    }

    return best;
  }
}
