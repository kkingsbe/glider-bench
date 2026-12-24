/** The mockup's data bar (not part of the design) and the page's controls row. */
import { modeLabel } from "../src/lib/format";
import { modesOf, settingsOf, STARTS, writeView } from "../src/compare/view";
import { h, keepFocus } from "./dom";
import { DATA_SETS, type DataSet, type Scene, type Store } from "./state";

const SETS: Record<DataSet, string> = {
  real: "Real",
  full: "Full grid (made up)",
  bare: "Bare",
  empty: "Empty",
};

export function mountDataBar(host: HTMLElement, store: Store): void {
  const note = h("span");
  const buttons = DATA_SETS.map((d) =>
    h(
      "button",
      { type: "button", class: "btn small", "data-set": d, click: () => void store.setData(d) },
      SETS[d],
    ),
  );
  host.replaceChildren(h("b", {}, "Mockup data"), ...buttons, note);
  const draw = (scene: Scene) => {
    for (const b of buttons) b.setAttribute("aria-pressed", String(b.dataset.set === scene.set));
    note.textContent =
      scene.set === "real"
        ? "The runs in data/runs when make_data.py ran."
        : "Invented: every number here is made up.";
  };
  draw(store.get());
  store.subscribe((scene, change) => change === "scene" && draw(scene));
}

function toggle(
  label: string,
  options: readonly [value: string, text: string][],
  value: string,
  onChange: (value: string) => void,
): HTMLElement {
  return h(
    "div",
    { class: "switch", role: "group", "aria-label": label },
    ...options.map(([v, text]) =>
      h(
        "button",
        {
          type: "button",
          class: "btn",
          "data-key": `${label}:${v}`,
          "aria-pressed": String(v === value),
          click: () => onChange(v),
        },
        text,
      ),
    ),
  );
}

function menu(
  label: string,
  options: readonly [value: string, text: string][],
  value: string,
  onChange: (value: string) => void,
): HTMLElement {
  const select = h(
    "select",
    { class: "select", "data-key": label, change: () => onChange(select.value) },
    ...options.map(([v, text]) => h("option", { value: v }, text)),
  );
  select.value = value;
  return h("label", { class: "menu" }, label, select);
}

export function mountControls(host: HTMLElement, store: Store): void {
  const draw = ({ data, edition, view, columns }: Scene) => {
    const settings = settingsOf(edition);
    keepFocus(host, () =>
      host.replaceChildren(
        h("h1", {}, "Compare"),
        toggle(
          "Mode",
          modesOf(edition).map((m) => [m, modeLabel(m)]),
          view.mode,
          (mode) => store.setView({ mode: mode as typeof view.mode }),
        ),
        toggle(
          "Starting design",
          STARTS.map((v) => [v, v === "blank" ? "Blank" : "Starter"]),
          view.start,
          (start) => store.setView({ start: start as typeof view.start }),
        ),
        ...(columns.length
          ? [
              toggle(
                "Class",
                columns.map((c) => [c.classId, c.label]),
                view.classId,
                (classId) => store.setView({ classId }),
              ),
            ]
          : []),
        menu(
          "Benchmark",
          data.compare.editions.map((e) => [e.id, e.label]),
          edition.id,
          (id) => store.setView({ edition: id }),
        ),
        ...(settings.length > 1
          ? [
              menu(
                "Settings",
                settings.map((v) => [v, v || "Default"]),
                view.settings,
                (v) => store.setView({ settings: v }),
              ),
            ]
          : []),
      ),
    );
  };
  draw(store.get());
  store.subscribe((scene, change) => change === "scene" && draw(scene));
}

/** Keeps the address saying what is on show, so that a reload and a screenshot get the same page. */
export function mirrorAddress(store: Store): void {
  store.subscribe(({ set, view, data }, change) => {
    if (change !== "scene") return;
    const out = writeView(view, data.compare);
    if (set !== "real") out.set("data", set);
    const theme = new URLSearchParams(location.search).get("theme");
    if (theme) out.set("theme", theme);
    history.replaceState(null, "", `${location.pathname}${out.size ? `?${out}` : ""}`);
  });
}
