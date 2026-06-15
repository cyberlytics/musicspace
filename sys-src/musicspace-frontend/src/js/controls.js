import { Gesture } from "@use-gesture/vanilla";

export function bindControls({ canvas, mapEl, labelEl, viewport, tiles }) {
  const titleEl = labelEl.querySelector(".t");
  const artistEl = labelEl.querySelector(".a");

  const cursor = { x: 0, y: 0, inside: false };
  const state = {
    dragging: false,
    pinchPrev: 1,
    pinchOrigin: [0, 0],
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
    artistEl.textContent = hit.p.artist || "";

    labelEl.style.left = `${hit.x}px`;
    labelEl.style.top = `${hit.y + coverHalfPx() + 6}px`;
    labelEl.style.display = "block";
  };

  const updateHover = () => {
    if (!cursor.inside || state.dragging) return hideHover();

    const hit = tiles.pick(cursor.x, cursor.y);
    hit ? showHover(hit) : hideHover();
  };

  const openAt = (x, y) => {
    const id = tiles.pick(x, y)?.p.id;
    if (!id) return;

    window.open(`https://open.spotify.com/track/${id}`, "_blank", "noopener");
  };

  const onPointerMove = (e) => {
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

  canvas.addEventListener("pointermove", onPointerMove);
  canvas.addEventListener("pointerleave", onPointerLeave);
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

      onDragEnd({ tap, xy }) {
        state.dragging = false;

        if (tap) {
          const { x, y } = localXY(xy);
          openAt(x, y);
        } else {
          updateHover();
        }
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
    canvas.removeEventListener("wheel", onWheel);
    gesture.destroy?.();
  };
}