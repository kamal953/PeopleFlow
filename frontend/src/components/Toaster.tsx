import { useSyncExternalStore } from "react";
import { dismiss, getToasts, subscribe } from "./toast";

export default function Toaster() {
  const toasts = useSyncExternalStore(subscribe, getToasts);
  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          role="status"
          className="pointer-events-auto flex max-w-md items-center gap-3 rounded-lg bg-slate-900 px-4 py-2.5 text-sm text-white shadow-lg"
        >
          <span aria-hidden className="text-green-400">✓</span>
          <span>{t.message}</span>
          <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="text-slate-400 hover:text-white">
            ×
          </button>
        </div>
      ))}
    </div>
  );
}
