import { useEffect, useId, useRef } from "react";
import { CalendarClock, X } from "lucide-react";
import { formatExifDate, type ExifBreakdownRow } from "./exifDates";

/**
 * Amber acknowledgement for the one case the operator must actually read:
 * the camera's EXIF date out-voted the date they typed, so the flight was
 * stored under a different date and counts toward that date's W1–W4 week.
 *
 * Native <dialog> (same shell as ConfirmDialog): ESC closes, the backdrop is
 * inert, focus is trapped while open and restored to the trigger on close.
 * Deliberately never red — nothing failed, the flight was saved.
 */
export default function ExifDateModal({
  enteredDate,
  recordedDate,
  breakdown,
  moreCount = 0,
  yearNote,
  onClose,
}: {
  enteredDate: string;
  recordedDate: string;
  breakdown: ExifBreakdownRow[];
  moreCount?: number;
  yearNote?: string;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => {
      dialog?.close();
    };
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-description`}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-lg max-h-[90dvh] overflow-y-auto rounded-3xl border border-slate-200 bg-white p-6 text-slate-900 shadow-2xl backdrop:bg-slate-900/50"
    >
      <div className="flex items-start gap-3">
        <div className="p-2.5 rounded-xl bg-amber-50 text-amber-600 shrink-0">
          <CalendarClock size={18} aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <h2 id={`${id}-title`} className="text-lg font-bold text-slate-800">
            Flight saved with the camera's date
          </h2>
          <p id={`${id}-description`} className="mt-1 text-sm text-slate-600 leading-relaxed">
            Most frames carried their own capture date, so it replaced the date you entered.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="p-1.5 rounded-full text-slate-400 hover:bg-slate-100 hover:text-slate-700 transition-colors duration-150 ease-out cursor-pointer focus-visible:outline-2 focus-visible:outline-[#005D90] focus-visible:outline-offset-2 motion-reduce:transition-none shrink-0"
        >
          <X size={16} aria-hidden="true" />
        </button>
      </div>

      <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div className="bg-slate-50 rounded-2xl p-4">
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">You entered</p>
          <p className="text-sm font-bold text-slate-700 tabular-nums mt-1">{formatExifDate(enteredDate)}</p>
        </div>
        <div className="bg-amber-50 rounded-2xl p-4 border border-amber-200">
          <p className="text-[10px] font-black uppercase tracking-widest text-amber-700/70">Recorded as</p>
          <p className="text-sm font-black text-amber-800 tabular-nums mt-1">{formatExifDate(recordedDate)}</p>
        </div>
      </div>

      <p className="mt-4 text-sm text-slate-600 leading-relaxed">
        This flight counts in the week of <span className="font-semibold text-slate-800">{formatExifDate(recordedDate)}</span>,
        not the date you typed.
      </p>

      {breakdown.length > 0 && (
        <div className="mt-4">
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-1">Camera dates on these frames</p>
          {breakdown.map((row) => (
            <div key={row.date} className="flex items-center justify-between gap-4 py-2 border-b border-slate-100 last:border-0">
              <span className="text-xs font-medium text-slate-600">{formatExifDate(row.date)}</span>
              <span className="text-xs font-bold text-slate-800 tabular-nums">
                {row.count} {row.count === 1 ? "frame" : "frames"}
              </span>
            </div>
          ))}
          {moreCount > 0 && <p className="text-[11px] text-slate-400 pt-2">+{moreCount} more dates</p>}
        </div>
      )}

      {yearNote && (
        <p className="mt-4 p-3 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-700 leading-relaxed">
          {yearNote}
        </p>
      )}

      <button
        type="button"
        autoFocus
        onClick={onClose}
        className="mt-6 w-full h-11 bg-[#005D90] text-white font-bold rounded-xl hover:bg-[#004a7c] transition-colors duration-150 ease-out cursor-pointer focus-visible:outline-2 focus-visible:outline-white focus-visible:outline-offset-2 motion-reduce:transition-none"
      >
        Got it
      </button>
    </dialog>
  );
}
