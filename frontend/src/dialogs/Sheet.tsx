import {
  useEffect,
  type MouseEvent,
  type ReactNode,
  type RefObject,
  type SyntheticEvent,
} from "react";
import s from "./Sheet.module.css";

interface SheetProps {
  /** The native element: the owner closes the dialog through it (`ref.current.close()`). */
  ref: RefObject<HTMLDialogElement | null>;
  /** Extra class names (the module's own, for the dialog width). */
  className?: string;
  /** Called after the dialog has closed, however it was closed (Escape, backdrop, a button, `close()`). */
  onClosed: () => void;
  children: ReactNode;
}

/**
 * A modal native `<dialog class="sheet">`. It is opened with showModal() when mounted (focus trap, Escape,
 * backdrop and top layer come from the browser) and closes itself on a click on the backdrop. The owner
 * unmounts it from `onClosed`, so focus has already gone back to whatever opened it.
 */
export function Sheet({ ref, className = "", onClosed, children }: SheetProps) {
  // Set once, on mount; callers pass a ref object so they can close the dialog themselves.
  useEffect(() => {
    const dlg = ref.current;
    if (!dlg) return;
    if (!dlg.open) dlg.showModal();
    return () => {
      if (dlg.open) dlg.close();
    };
  }, [ref]);

  const onClose = (e: SyntheticEvent<HTMLDialogElement>) => {
    // Strict Mode mounts, unmounts and mounts again: the close of the first pass arrives after the reopening.
    if (e.currentTarget.open) return;
    onClosed();
  };
  const onClick = (e: MouseEvent<HTMLDialogElement>) => {
    if (e.target === e.currentTarget) e.currentTarget.close(); // backdrop
  };
  return (
    <dialog
      className={`sheet ${s.sheet} ${className}`}
      ref={ref}
      onClose={onClose}
      onClick={onClick}
    >
      {children}
    </dialog>
  );
}

const ICON_CLOSE = (
  <svg viewBox="0 0 16 16" aria-hidden="true">
    <path d="M3.5 3.5l9 9M12.5 3.5l-9 9" />
  </svg>
);

/** The close button every sheet header carries. */
export function CloseButton({ dialog }: { dialog: { current: HTMLDialogElement | null } }) {
  return (
    <button
      type="button"
      className="btn quiet icon-btn"
      aria-label="Close"
      onClick={() => dialog.current?.close()}
    >
      {ICON_CLOSE}
    </button>
  );
}
