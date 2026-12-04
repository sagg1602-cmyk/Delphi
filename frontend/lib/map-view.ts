// Pan and zoom math for the knowledge map. Pure, so it can be checked without a browser.
// A View maps a canvas point (cx, cy) to the screen at (x + cx * scale, y + cy * scale).

export type View = { x: number; y: number; scale: number };

export const INITIAL_VIEW: View = { x: 0, y: 0, scale: 1 };
export const MIN_SCALE = 0.5;
export const MAX_SCALE = 2;
export const DRAG_THRESHOLD_PX = 4;

export function clampScale(scale: number): number {
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));
}

// Zoom by `factor`, keeping the canvas point under the screen point (px, py) where it is.
export function zoomAt(view: View, factor: number, px: number, py: number): View {
  const scale = clampScale(view.scale * factor);
  const canvasX = (px - view.x) / view.scale;
  const canvasY = (py - view.y) / view.scale;
  return { scale, x: px - canvasX * scale, y: py - canvasY * scale };
}

// A press that moves less than the threshold is a click, not a drag.
export function isDrag(dx: number, dy: number): boolean {
  return Math.hypot(dx, dy) >= DRAG_THRESHOLD_PX;
}
