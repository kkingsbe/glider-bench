import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { CheckIcon, CopyIcon } from "./icons";
import c from "./common.module.css";

/**
 * Markup from the legacy drawing code (a wind mark, a break mark, the status mark) that arrives as a string. The wrapper takes
 * no part in layout (`display: contents`), so the svg is laid out as the child of whatever holds it.
 */
export function Raw({ html }: { html: string }) {
  return <span style={{ display: "contents" }} dangerouslySetInnerHTML={{ __html: html }} />;
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.className = c.sr ?? "";
    ta.setAttribute("aria-hidden", "true");
    ta.value = text;
    document.body.append(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      /* blocked */
    }
    ta.remove();
    return ok;
  }
}

/** Copy button that flips to "Copied" for a moment. */
export function CopyButton({ getText, label = "Copy" }: { getText: () => string; label?: string }) {
  const [state, setState] = useState<"idle" | "ok" | "fail">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const onClick = async () => {
    const ok = await copyText(getText());
    setState(ok ? "ok" : "fail");
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), 1600);
  };
  return (
    <button type="button" className="btn small" onClick={() => void onClick()}>
      {state === "ok" ? <CheckIcon /> : <CopyIcon />}
      <span>{state === "ok" ? "Copied" : state === "fail" ? "Copy failed" : label}</span>
    </button>
  );
}

export interface TabItem<T extends string> {
  id: T;
  label: string;
}

interface TablistProps<T extends string> {
  items: readonly TabItem<T>[];
  selected: T;
  onSelect: (id: T) => void;
  label: string;
  /** Tab ids are `${idPrefix}-${id}`. */
  idPrefix: string;
  panelId: (id: T) => string;
  className?: string;
}

/** Roving-tabindex tablist: the selected tab is the one Tab stop, arrows, Home and End move and select. */
export function Tablist<T extends string>({
  items,
  selected,
  onSelect,
  label,
  idPrefix,
  panelId,
  className,
}: TablistProps<T>) {
  const refs = useRef(new Map<T, HTMLButtonElement>());
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const ids = items.map((i) => i.id);
    const i = ids.indexOf(selected);
    let n: T | undefined;
    if (e.key === "ArrowRight") n = ids[(i + 1) % ids.length];
    else if (e.key === "ArrowLeft") n = ids[(i - 1 + ids.length) % ids.length];
    else if (e.key === "Home") n = ids[0];
    else if (e.key === "End") n = ids[ids.length - 1];
    if (n === undefined) return;
    e.preventDefault();
    onSelect(n);
    refs.current.get(n)?.focus();
  };
  return (
    <div className={className} role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {items.map((it) => (
        <button
          key={it.id}
          ref={(el) => {
            if (el) refs.current.set(it.id, el);
            else refs.current.delete(it.id);
          }}
          type="button"
          role="tab"
          id={`${idPrefix}-${it.id}`}
          aria-selected={it.id === selected}
          aria-controls={panelId(it.id)}
          tabIndex={it.id === selected ? 0 : -1}
          onClick={() => onSelect(it.id)}
        >
          {it.label}
        </button>
      ))}
    </div>
  );
}
