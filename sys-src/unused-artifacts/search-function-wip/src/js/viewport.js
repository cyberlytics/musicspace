import { COVER_PX, MIN_ZOOM, PREFETCH, VIEW_HALF, WORLD } from "./config.js";
import { clamp } from "./utils.js";

export class Viewport {
  constructor(mapEl, camera, uniforms, bounds, maxZoom) {
    this.el = mapEl;
    this.camera = camera;
    this.uniforms = uniforms;

    this.x = 0;
    this.y = 0;
    this.zoom = MIN_ZOOM;
    this.maxZoom = maxZoom;

    this.setBounds(bounds);
  }

  setBounds(bounds) {
    const [minX, minY, maxX, maxY] = bounds;
    const span = Math.max(maxX - minX || 1, maxY - minY || 1);

    this.bounds = bounds;
    this.scale = WORLD / span;
    this.offX = -(minX + (maxX - minX) / 2) * this.scale;
    this.offY = -(minY + (maxY - minY) / 2) * this.scale;
  }

  worldX(x) {
    return x * this.scale + this.offX;
  }

  worldY(y) {
    return y * this.scale + this.offY;
  }

  tileRect(z, tx, ty) {
    const [minX, minY, maxX, maxY] = this.bounds;
    const n = 1 << z;
    const sx = (maxX - minX) / n;
    const sy = (maxY - minY) / n;
    const x0 = minX + tx * sx;
    const y0 = minY + ty * sy;

    return {
      minX: this.worldX(x0),
      maxX: this.worldX(x0 + sx),
      minY: this.worldY(y0),
      maxY: this.worldY(y0 + sy),
    };
  }

  get spread() {
    return Math.max(this.zoom, 1);
  }

  halfExtents() {
    const aspect = this.el.clientWidth / this.el.clientHeight || 1;
    const halfH = VIEW_HALF / Math.min(this.zoom, 1);

    return { halfW: halfH * aspect, halfH };
  }

  ndc(px, py) {
    return {
      x: (px / this.el.clientWidth) * 2 - 1,
      y: -((py / this.el.clientHeight) * 2 - 1),
    };
  }

  resize(renderer) {
    const w = this.el.clientWidth;
    const h = this.el.clientHeight;

    renderer.setSize(w, h);

    const worldPerPx = (2 * VIEW_HALF) / h;
    const coverHalf = (COVER_PX / 2) * worldPerPx;
    this.uniforms.uHalf.value.set(coverHalf, coverHalf);

    this.sync();
  }

  sync() {
    const { halfW, halfH } = this.halfExtents();

    this.camera.left = -halfW;
    this.camera.right = halfW;
    this.camera.top = halfH;
    this.camera.bottom = -halfH;
    this.camera.position.x = this.x;
    this.camera.position.y = this.y;
    this.camera.updateProjectionMatrix();

    this.uniforms.uSpread.value = this.spread;

    this.onChange?.();
  }

  screenToBase(px, py) {
    const { halfW, halfH } = this.halfExtents();
    const { x: ndcX, y: ndcY } = this.ndc(px, py);
    const s = this.spread;

    return {
      x: (this.x + ndcX * halfW) / s,
      y: (this.y + ndcY * halfH) / s,
    };
  }

  visibleBaseRect() {
    const { halfW, halfH } = this.halfExtents();
    const s = this.spread;

    return {
      minX: (this.x - halfW * PREFETCH) / s,
      maxX: (this.x + halfW * PREFETCH) / s,
      minY: (this.y - halfH * PREFETCH) / s,
      maxY: (this.y + halfH * PREFETCH) / s,
    };
  }

  pan(dx, dy) {
    const { halfW, halfH } = this.halfExtents();

    this.x -= (dx / this.el.clientWidth) * halfW * 2;
    this.y += (dy / this.el.clientHeight) * halfH * 2;

    this.sync();
  }

  zoomAt(px, py, factor) {
    const { x: ndcX, y: ndcY } = this.ndc(px, py);
    const base = this.screenToBase(px, py);

    this.zoom = clamp(this.zoom * factor, MIN_ZOOM, this.maxZoom);

    const { halfW, halfH } = this.halfExtents();
    this.x = base.x * this.spread - ndcX * halfW;
    this.y = base.y * this.spread - ndcY * halfH;

    this.sync();
  }

  reset() {
    this.x = 0;
    this.y = 0;
    this.zoom = MIN_ZOOM;
    this.sync();
  }

  jumpTo(apiX, apiY, tileDepth){
      const wX = this.worldX(apiX);
      const wY = this.worldY(apiY);
      const targetZoom = Math.pow(2, tileDepth || 4); 
      this.zoom = clamp(targetZoom, MIN_ZOOM, this.maxZoom);
      this.x = wX * this.spread;
      this.y = wY * this.spread;
      this.sync();
  }

  isAtInitial() {
    return this.x === 0 && this.y === 0 && this.zoom === MIN_ZOOM;
  }
}
