/** A landing: a dot where it came down, or an arrowhead on the edge when that is off the field. */
import { svg } from "./dom";
import type { Geometry } from "./field-geometry";
import type { Landing } from "./state";

type Way = "up" | "down" | "left" | "right";

/** An arrowhead whose tip is at x,y. */
function drawArrow(way: Way, x: number, y: number, size: number, cls: string): SVGPathElement {
  const half = size * 0.6;
  const d = {
    up: `M${x} ${y}l${half} ${size}h${-2 * half}Z`,
    down: `M${x} ${y}l${half} ${-size}h${-2 * half}Z`,
    left: `M${x} ${y}l${size} ${-half}v${2 * half}Z`,
    right: `M${x} ${y}l${-size} ${-half}v${2 * half}Z`,
  }[way];
  return svg("path", { class: cls, d });
}

/** `marked` is the marked model's: larger and bright. */
export function landingMark(geo: Geometry, l: Landing, marked: boolean): SVGElement {
  const x = geo.x(l.x_m);
  const y = geo.y(l.y_m);
  // Only the marked model's broken flights are red: the others stay grey.
  const cls = marked ? `landing mine${l.broke ? " broke" : ""}` : "landing";
  // Smaller on the phone's strip, where a metre is only a few px.
  const size = marked ? (geo.phone ? 7 : 9) : geo.phone ? 5 : 6;
  const r = marked ? (geo.phone ? 2.2 : 3.2) : geo.phone ? 1.4 : 2.1;
  const along = Math.min(geo.width - 6, Math.max(6, x));
  const across = Math.min(geo.height - 6, Math.max(6, y));
  if (l.x_m > geo.end + 0.5) return drawArrow("right", geo.width - 2, across, size, cls);
  if (x < 3) return drawArrow("left", 2, across, size, cls);
  if (y < 3) return drawArrow("up", along, 1, size, cls);
  if (y > geo.height - 3) return drawArrow("down", along, geo.height - 1, size, cls);
  return svg("circle", { class: cls, cx: x.toFixed(1), cy: y.toFixed(1), r });
}
