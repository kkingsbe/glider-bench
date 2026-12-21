// The HTML labels over the canvas: created once, moved every frame (outside React) by projecting their world points.

import type { Camera } from "three";
import { Vector3 } from "three";
import { placeLabel, type LabelAnchor, type Placed } from "./labels";
import type { Vec3 } from "./types";

export interface LabelOptions {
  anchor?: LabelAnchor;
  cls?: string;
  dy?: number;
  prio?: number;
  declutter?: boolean;
}

interface Label {
  el: HTMLSpanElement;
  v: Vector3;
  group: string;
  anchor: LabelAnchor;
  dy: number;
  prio: number;
  declutter: boolean;
  w: number;
  h: number;
}

export class LabelSet {
  private host: HTMLElement | null = null;
  private readonly labels: Label[] = [];
  private readonly tmp = new Vector3();

  /** The element the labels live in (null when it goes away). */
  mount(el: HTMLElement | null): void {
    this.host = el;
    if (el) for (const l of this.labels) el.appendChild(l.el);
  }

  add(group: string, text: string, v: Vec3, o: LabelOptions = {}): void {
    const el = document.createElement("span");
    el.className = `pl-label ${o.cls ?? ""}`;
    el.textContent = text;
    el.style.visibility = "hidden";
    this.host?.appendChild(el);
    this.labels.push({
      el,
      v: new Vector3(v[0], v[1], v[2]),
      group,
      anchor: o.anchor ?? "c",
      dy: o.dy ?? 0,
      prio: o.prio ?? 0,
      declutter: !!o.declutter,
      w: 0,
      h: 0,
    });
  }

  clear(group: string): void {
    for (let i = this.labels.length - 1; i >= 0; i--) {
      if (this.labels[i]!.group === group) {
        this.labels[i]!.el.remove();
        this.labels.splice(i, 1);
      }
    }
  }

  clearAll(): void {
    for (const l of this.labels) l.el.remove();
    this.labels.length = 0;
  }

  /** The stage changed size: measure the labels again. */
  resetSizes(): void {
    for (const l of this.labels) l.w = 0;
  }

  /** Place every label of an on group; hide the rest. Highest priority first, so a lower one yields to it. */
  update(camera: Camera, size: { w: number; h: number }, groups: Record<string, boolean>): void {
    const placed: Placed[] = [];
    const order = this.labels.filter((l) => groups[l.group]).sort((a, b) => b.prio - a.prio);
    for (const l of this.labels) if (!groups[l.group]) l.el.style.visibility = "hidden";
    for (const l of order) {
      this.tmp.copy(l.v).project(camera);
      if (!l.w) {
        const r = l.el.getBoundingClientRect();
        l.w = r.width || 20;
        l.h = r.height || 14;
      }
      const at = placeLabel(
        l,
        {
          x: (this.tmp.x * 0.5 + 0.5) * size.w,
          y: (-this.tmp.y * 0.5 + 0.5) * size.h,
          z: this.tmp.z,
        },
        size,
        placed,
      );
      if (!at) {
        l.el.style.visibility = "hidden";
        continue;
      }
      l.el.style.visibility = "visible";
      l.el.style.transform = `translate(${at.left.toFixed(1)}px, ${at.top.toFixed(1)}px)`;
    }
  }
}
