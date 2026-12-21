import c from "./common.module.css";

export const cx = (...names: (string | false | null | undefined)[]): string =>
  names.filter(Boolean).join(" ");

/** The visually-hidden class: still in the accessibility tree. */
export const sr = c.sr;
