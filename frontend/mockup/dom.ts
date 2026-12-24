/** Building DOM and SVG without React, for the mockup only. */

type Attrs = Record<string, string | number | boolean | null | undefined | ((e: Event) => void)>;
type Child = Node | string | number | false | null | undefined;

function fill<E extends Element>(el: E, attrs: Attrs, children: readonly Child[]): E {
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (typeof v === "function") el.addEventListener(k, v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of children)
    if (c !== false && c !== null && c !== undefined)
      el.append(String(c) === c || typeof c === "number" ? String(c) : c);
  return el;
}

export const h = <K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Attrs = {},
  ...children: Child[]
): HTMLElementTagNameMap[K] => fill(document.createElement(tag), attrs, children);

export const svg = <K extends keyof SVGElementTagNameMap>(
  tag: K,
  attrs: Attrs = {},
  ...children: Child[]
): SVGElementTagNameMap[K] =>
  fill(document.createElementNS("http://www.w3.org/2000/svg", tag), attrs, children);

/** Keeps the keyboard's place when `root` is built again: elements carry `data-key`. */
export function keepFocus(root: HTMLElement, rebuild: () => void): void {
  const at = document.activeElement;
  const key = at instanceof Element && root.contains(at) ? at.getAttribute("data-key") : null;
  rebuild();
  if (key) root.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`)?.focus();
}
