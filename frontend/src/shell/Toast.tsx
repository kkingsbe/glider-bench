import { useEffect, useRef } from "react";
import { hideToast, useToast } from "../lib/toast";

export function Toast() {
  const t = useToast();
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const { id, ms, visible } = t;

  const disarm = () => clearTimeout(timer.current);
  const arm = () => {
    clearTimeout(timer.current);
    timer.current = setTimeout(hideToast, ms);
  };

  // A new toast (new id) restarts the countdown.
  useEffect(() => {
    if (id === 0) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(hideToast, ms);
    return () => clearTimeout(timer.current);
  }, [id, ms]);

  return (
    <div
      id="toast"
      className="toast"
      role="status"
      aria-live="polite"
      hidden={!visible}
      onPointerEnter={disarm}
      onFocus={disarm}
      onPointerLeave={arm}
      onBlur={arm}
    >
      {t.msg}
      {t.action && (
        <button
          type="button"
          className="toast-act"
          onClick={() => {
            const run = t.action?.run;
            hideToast();
            disarm();
            run?.();
          }}
        >
          {t.action.label}
        </button>
      )}
    </div>
  );
}
