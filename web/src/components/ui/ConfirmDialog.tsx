import { useEffect, useId, useRef, type ReactNode } from "react";

export default function ConfirmDialog({ title, children, confirmLabel, busy = false, destructive = true, error = null, onCancel, onConfirm, onRetry }: {
  title: string; children: ReactNode; confirmLabel: string; busy?: boolean; destructive?: boolean;
  error?: string | null;
  onCancel: () => void; onConfirm: () => void; onRetry?: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => { dialog?.close(); };
  }, []);

  return (
    <dialog ref={ref} aria-labelledby={id} aria-describedby={`${id}-description`}
      onCancel={(event) => { event.preventDefault(); if (!busy) onCancel(); }}
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl border border-slate-200 bg-white p-6 text-slate-900 shadow-2xl backdrop:bg-slate-900/50">
      <h2 id={id} className="text-lg font-bold">{title}</h2>
      <div id={`${id}-description`} className="mt-2 text-sm text-slate-600">{children}</div>
      {error && (
        <div role="alert" aria-live="assertive" className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-800">
          <p>{error}</p>
          <button type="button" autoFocus disabled={busy} onClick={onRetry ?? onConfirm} className="mt-2 font-semibold underline underline-offset-2 disabled:opacity-50">
            {busy ? "Retrying…" : "Retry"}
          </button>
        </div>
      )}
      <div className="mt-6 flex justify-end gap-3">
        <button type="button" autoFocus disabled={busy} onClick={onCancel} className="rounded-xl bg-slate-100 px-4 py-2 text-sm font-semibold disabled:opacity-50">Cancel</button>
        <button type="button" disabled={busy} onClick={onConfirm} className={`rounded-xl px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 ${destructive ? "bg-red-700" : "bg-[#005D90]"}`}>
          {busy ? "Working…" : confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
