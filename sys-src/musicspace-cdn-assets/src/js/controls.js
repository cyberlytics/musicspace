import { Gesture } from "@use-gesture/vanilla";

import { SERVICE_KEY } from "./config.js";

function getService() {
  return localStorage.getItem(SERVICE_KEY) === "apple" ? "apple" : "spotify";
}

function formatArtist(p) {
  if (!p.artist) return "";
  return p.extraArtists > 0 ? `${p.artist} +${p.extraArtists}` : p.artist;
}

function openTrack(p) {
  const service = getService();

  if (service === "apple") {
    if (p.appleId) {
      window.open(
        `https://music.apple.com/song/${p.appleId}`,
        "_blank",
        "noopener",
      );
    } else {
      const term = encodeURIComponent(
        `${p.name || ""} ${p.artist || ""}`.trim(),
      );
      window.open(
        `https://music.apple.com/search?term=${term}`,
        "_blank",
        "noopener",
      );
    }
    return;
  }

  if (!p.id) return;
  window.open(`https://open.spotify.com/track/${p.id}`, "_blank", "noopener");
}

export function bindControls({ canvas, mapEl, labelEl, viewport, tiles }) {
  const titleEl = labelEl.querySelector(".t");
  const artistEl = labelEl.querySelector(".a");

  const cursor = { x: 0, y: 0, inside: false };
  const state = {
    dragging: false,
    pinchPrev: 1,
    pinchOrigin: [0, 0],
    isTouch: false,
  };

  canvas.style.touchAction = "none";

  const localXY = ([clientX, clientY]) => {
    const { left, top } = canvas.getBoundingClientRect();
    return { x: clientX - left, y: clientY - top };
  };

  const localEvent = (e) => localXY([e.clientX, e.clientY]);

  const setCursor = (kind) => {
    mapEl.style.cursor = kind;
  };

  const hideHover = () => {
    labelEl.style.display = "none";
    setCursor(state.dragging ? "grabbing" : "grab");
  };

  const coverHalfPx = () => {
    const { halfH } = viewport.halfExtents();
    return (tiles.uniforms.uHalf.value.y / halfH) * mapEl.clientHeight * 0.5;
  };

  const showHover = (hit) => {
    setCursor("pointer");

    titleEl.textContent = hit.p.name || "Untitled";
    artistEl.textContent = formatArtist(hit.p);

    labelEl.style.left = `${hit.x}px`;
    labelEl.style.top = `${hit.y + coverHalfPx() + 6}px`;
    labelEl.style.display = "block";
  };

  const updateHover = () => {
    if (state.isTouch || !cursor.inside || state.dragging) return hideHover();

    const hit = tiles.pick(cursor.x, cursor.y);
    if (hit) showHover(hit);
    else hideHover();
  };

  const openAt = (x, y) => {
    const hit = tiles.pick(x, y);
    if (hit) openTrack(hit.p);
  };

  const onPointerMove = (e) => {
    state.isTouch = e.pointerType !== "mouse";
    if (state.isTouch) return hideHover();

    Object.assign(cursor, localEvent(e), { inside: true });
    updateHover();
  };

  const onPointerLeave = () => {
    cursor.inside = false;
    hideHover();
  };

  const onWheel = (e) => {
    e.preventDefault();

    const { x, y } = localEvent(e);
    viewport.zoomAt(x, y, Math.exp(-e.deltaY * 0.0015));
    tiles.schedule(25);
  };

  const pinchMetric = ({ da, offset }) =>
    Number.isFinite(da?.[0]) && da[0] > 0 ? da[0] : offset[0];

  const tap = { x: 0, y: 0, t: 0, pid: null, multi: false };
  let activePointers = 0;

  const onPointerDown = (e) => {
    activePointers += 1;
    if (activePointers > 1) {
      tap.multi = true;
      return;
    }
    tap.multi = false;
    tap.pid = e.pointerId;
    tap.t = performance.now();
    Object.assign(tap, localEvent(e));
  };

  const onPointerUp = (e) => {
    if (activePointers > 0) activePointers -= 1;
    if (tap.multi || e.pointerId !== tap.pid) return;

    const { x, y } = localEvent(e);
    const moved = Math.hypot(x - tap.x, y - tap.y);
    if (moved <= 5 && performance.now() - tap.t <= 600) openAt(x, y);
  };

  const onPointerCancel = () => {
    if (activePointers > 0) activePointers -= 1;
    tap.multi = true;
  };

  canvas.addEventListener("pointermove", onPointerMove);
  canvas.addEventListener("pointerleave", onPointerLeave);
  canvas.addEventListener("pointerdown", onPointerDown);
  canvas.addEventListener("pointerup", onPointerUp);
  canvas.addEventListener("pointercancel", onPointerCancel);
  canvas.addEventListener("wheel", onWheel, { passive: false });

  const gesture = new Gesture(
    canvas,
    {
      onDragStart() {
        state.dragging = true;
        hideHover();
      },

      onDrag({ pinching, delta: [dx, dy] }) {
        if (pinching || (!dx && !dy)) return;

        viewport.pan(dx, dy);
        tiles.schedule(50);
      },

      onDragEnd() {
        state.dragging = false;
        updateHover();
      },

      onPinchStart(g) {
        state.dragging = true;
        state.pinchPrev = pinchMetric(g) || 1;
        state.pinchOrigin = g.origin;
        hideHover();
      },

      onPinch(g) {
        const metric = pinchMetric(g);
        const factor = metric / state.pinchPrev;

        state.pinchPrev = metric || state.pinchPrev;

        if (!Number.isFinite(factor) || factor <= 0) return;

        const dx = g.origin[0] - state.pinchOrigin[0];
        const dy = g.origin[1] - state.pinchOrigin[1];
        const { x, y } = localXY(g.origin);

        state.pinchOrigin = g.origin;

        viewport.pan(dx, dy);
        viewport.zoomAt(x, y, factor);
        tiles.schedule(25);
      },

      onPinchEnd() {
        state.dragging = false;
        updateHover();
      },
    },
    {
      drag: {
        filterTaps: true,
        tapsThreshold: 3,
      },
      pinch: {
        eventOptions: { passive: false },
      },
    },
  );

  return () => {
    canvas.removeEventListener("pointermove", onPointerMove);
    canvas.removeEventListener("pointerleave", onPointerLeave);
    canvas.removeEventListener("pointerdown", onPointerDown);
    canvas.removeEventListener("pointerup", onPointerUp);
    canvas.removeEventListener("pointercancel", onPointerCancel);
    canvas.removeEventListener("wheel", onWheel);
    gesture.destroy?.();
  };
}
