export type ExifBreakdownRow = { date: string; count: number };

/**
 * ISO `YYYY-MM-DD` (what the backend reports) → "5 November 2026".
 * Falls back to the raw string so an unexpected format never renders blank.
 */
export function formatExifDate(iso: string): string {
  const parsed = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}
