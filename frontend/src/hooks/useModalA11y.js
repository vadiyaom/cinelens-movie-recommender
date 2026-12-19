import { useEffect, useRef } from "react";

function getFocusableElements(container) {
  const selector = [
    "a[href]",
    "button:not([disabled])",
    "input:not([disabled])",
    "select:not([disabled])",
    "textarea:not([disabled])",
    "[tabindex]:not([tabindex='-1'])"
  ].join(", ");

  return Array.from(container.querySelectorAll(selector)).filter((el) => {
    if (el.hidden) return false;
    const style = window.getComputedStyle(el);
    return style.display !== "none" && style.visibility !== "hidden";
  });
}

/**
 * Shared accessibility hook for modal dialogs:
 * locks body scroll, focuses initial control, traps Tab navigation,
 * closes on Escape, and restores focus to triggerRef on close.
 */
export function useModalA11y({
  isOpen,
  dialogRef,
  initialFocusRef,
  triggerRef,
  onClose
}) {
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!isOpen) return undefined;

    document.body.classList.add("modal-open");
    initialFocusRef?.current?.focus();

    const returnTarget = triggerRef?.current;

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current?.();
        return;
      }

      if (event.key === "Tab" && dialogRef.current) {
        const focusables = getFocusableElements(dialogRef.current);
        if (focusables.length === 0) return;

        const first = focusables[0];
        const last = focusables[focusables.length - 1];

        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.classList.remove("modal-open");
      if (
        returnTarget &&
        typeof returnTarget.focus === "function" &&
        document.contains(returnTarget)
      ) {
        returnTarget.focus();
      }
    };
  }, [dialogRef, initialFocusRef, isOpen, triggerRef]);
}
