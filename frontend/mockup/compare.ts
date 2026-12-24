/** Wires the mockup's parts together. */
import { waitingText } from "../src/compare/table";
import { setTheme, theme } from "../src/lib/theme";
import { mountCharts } from "./charts";
import { mirrorAddress, mountControls, mountDataBar } from "./controls";
import { mountField } from "./field";
import { createStore } from "./state";
import { mountTable } from "./table";

const at = (id: string) => document.getElementById(id)!;

at("theme").addEventListener("click", () => {
  const next = theme() === "light" ? "dark" : "light";
  setTheme(next);
  const url = new URL(location.href);
  if (url.searchParams.has("theme")) url.searchParams.set("theme", next);
  history.replaceState(null, "", url);
});

try {
  const store = await createStore(new URLSearchParams(location.search));
  mirrorAddress(store);
  mountDataBar(at("mockbar"), store);
  mountControls(at("controls"), store);
  mountField(at("field"), store);
  mountTable(at("table"), store);

  const waiting = at("waiting");
  const say = () => {
    const { edition, columns } = store.get();
    const text = waitingText(edition.waiting);
    waiting.textContent = columns.length
      ? text
      : `No scored runs in benchmark ${edition.label} yet.${text && ` ${text}.`}`;
    waiting.hidden = !waiting.textContent;
  };
  say();
  store.subscribe((_, change) => change === "scene" && say());

  mountCharts(at("charts"), store);
} catch (e) {
  at("controls").textContent = e instanceof Error ? e.message : String(e);
  throw e;
}
