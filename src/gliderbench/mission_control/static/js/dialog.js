// The sheet dialog every Mission Control form opens in.

export const ICON_CLOSE = `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 3.5l9 9M12.5 3.5l-9 9"/></svg>`;

export const closeBtn = `<button type="button" class="btn quiet icon-btn" data-close aria-label="Close">${ICON_CLOSE}</button>`;

/** A modal <dialog class="sheet"> that removes itself on close. Backdrop and [data-close] close it. */
export function makeDialog(html, className = "") {
  const dlg = document.createElement("dialog");
  dlg.className = `sheet ${className}`;
  dlg.innerHTML = html;
  document.body.appendChild(dlg);
  dlg.addEventListener("close", () => dlg.remove());
  dlg.addEventListener("click", (e) => {
    if (e.target === dlg) dlg.close();           // backdrop
    if (e.target.closest("[data-close]")) dlg.close();
  });
  return dlg;
}
