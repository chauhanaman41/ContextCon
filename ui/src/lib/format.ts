import type { CurrencyCode, DateFmt, NumberLocale, Prefs } from "./prefs";

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

const SHORT_MONTHS = MONTHS.map((m) => m.slice(0, 3).toLowerCase());

export function formatDate(input: string | Date | null | undefined, fmt: DateFmt = "dmy-long", timeZone?: string, withTime = false): string {
  if (!input) return "Not provided";
  const d = input instanceof Date ? input : new Date(input);
  if (Number.isNaN(d.getTime())) return "Invalid date";
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: timeZone || undefined,
      year: "numeric",
      month: "long",
      day: "2-digit",
      hour: withTime ? "2-digit" : undefined,
      minute: withTime ? "2-digit" : undefined,
      hour12: true,
    }).formatToParts(d);
    const get = (t: string) => parts.find((p) => p.type === t)?.value || "";
    const day = get("day");
    const monthLong = get("month");
    const year = get("year");
    const monthIdx = MONTHS.findIndex((m) => m.toLowerCase() === monthLong.toLowerCase()) + 1;
    const base =
      fmt === "iso"
        ? `${year}-${String(monthIdx).padStart(2, "0")}-${day}`
        : fmt === "mdy-long"
        ? `${monthLong} ${Number(day)}, ${year}`
        : `${Number(day)} ${monthLong} ${year}`;
    if (!withTime) return base;
    const hr = get("hour");
    const min = get("minute");
    const dp = get("dayPeriod").toUpperCase();
    return `${base}, ${hr}:${min} ${dp}`;
  } catch {
    return d.toISOString().slice(0, 10);
  }
}

/** Parses common user-typed date styles and rejects impossible calendar dates (e.g. 30 Feb). */
export function parseFlexibleDate(raw: string): { ok: true; iso: string } | { ok: false; error: string } {
  const s = raw.trim().replace(/\s+/g, " ");
  if (!s) return { ok: false, error: "Enter a date (for example 31 December 2026)." };
  let y = 0, m = 0, d = 0;

  let match = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/);
  if (match) {
    y = Number(match[1]); m = Number(match[2]); d = Number(match[3]);
  } else if ((match = s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/))) {
    d = Number(match[1]); m = Number(match[2]); y = Number(match[3]);
  } else if ((match = s.match(/^(\d{1,2})\s+([A-Za-z]+),?\s+(\d{4})$/))) {
    d = Number(match[1]); y = Number(match[3]);
    const idx = SHORT_MONTHS.indexOf(match[2].slice(0, 3).toLowerCase());
    if (idx >= 0) m = idx + 1;
  } else if ((match = s.match(/^([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})$/))) {
    d = Number(match[2]); y = Number(match[3]);
    const idx = SHORT_MONTHS.indexOf(match[1].slice(0, 3).toLowerCase());
    if (idx >= 0) m = idx + 1;
  } else {
    return { ok: false, error: "Use a standard date like 31 December 2026, 31/12/2026 or 2026-12-31." };
  }

  if (y < 1900 || y > 2200 || m < 1 || m > 12 || d < 1 || d > 31) {
    return { ok: false, error: "That date is outside the valid calendar range." };
  }
  const check = new Date(Date.UTC(y, m - 1, d));
  if (check.getUTCFullYear() !== y || check.getUTCMonth() !== m - 1 || check.getUTCDate() !== d) {
    return { ok: false, error: `That calendar date does not exist (${d} ${MONTHS[m - 1]} ${y}).` };
  }
  return { ok: true, iso: `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}` };
}

export function formatNumber(n: number | null | undefined, locale: NumberLocale = "en-IN", maxFrac = 0): string {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "Not provided";
  try {
    return new Intl.NumberFormat(locale, { maximumFractionDigits: maxFrac }).format(Number(n));
  } catch {
    return String(n);
  }
}

export function formatCurrency(n: number, currency: CurrencyCode = "INR", locale: NumberLocale = "en-IN"): string {
  try {
    return new Intl.NumberFormat(locale, { style: "currency", currency, maximumFractionDigits: 0 }).format(n);
  } catch {
    return `${currency} ${n}`;
  }
}

export function normalizePhone(raw: string): string {
  return raw.replace(/[\s()-]/g, "").trim();
}

const COMMON_EMAIL_DOMAINS: Record<string, string> = {
  "gmial.com": "gmail.com",
  "gmal.com": "gmail.com",
  "gamil.com": "gmail.com",
  "gmail.con": "gmail.com",
  "gmail.co": "gmail.com",
  "yaho.com": "yahoo.com",
  "yahooo.com": "yahoo.com",
  "yahho.com": "yahoo.com",
  "hotmial.com": "hotmail.com",
  "hotnail.com": "hotmail.com",
  "outlok.com": "outlook.com",
  "outllok.com": "outlook.com",
  "icoud.com": "icloud.com",
  "protonmial.com": "protonmail.com",
};

export function suggestEmailTypo(email: string): string | null {
  const cleaned = email.trim().toLowerCase();
  const at = cleaned.indexOf("@");
  if (at <= 0 || at === cleaned.length - 1) return null;
  const local = cleaned.slice(0, at);
  const domain = cleaned.slice(at + 1);
  const fix = COMMON_EMAIL_DOMAINS[domain];
  return fix ? `${local}@${fix}` : null;
}

export function makeErrorRef(): string {
  const rand = Math.random().toString(36).slice(2, 7).toUpperCase();
  const ts = Date.now().toString(36).slice(-4).toUpperCase();
  return `QH-${ts}-${rand}`;
}

export function levenshtein(a: string, b: string): number {
  const s = a.toLowerCase();
  const t = b.toLowerCase();
  if (s === t) return 0;
  if (!s.length) return t.length;
  if (!t.length) return s.length;
  if (Math.abs(s.length - t.length) > 2) return 99;
  const prev = Array.from({ length: t.length + 1 }, (_, i) => i);
  for (let i = 1; i <= s.length; i++) {
    let curr = i;
    for (let j = 1; j <= t.length; j++) {
      const next = prev[j - 1] + (s[i - 1] === t[j - 1] ? 0 : 1);
      const val = Math.min(next, prev[j] + 1, curr + 1);
      prev[j - 1] = curr;
      curr = val;
    }
    prev[t.length] = curr;
  }
  return prev[t.length];
}

export function fuzzyMatch(haystack: string, rawQuery: string): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const compactQ = q.replace(/[\s-]/g, "");
  const h = haystack.toLowerCase();
  if (h.includes(q) || h.replace(/[\s-]/g, "").includes(compactQ)) return true;
  const tokens = h.split(/[\s,._:/-]+/).filter(Boolean);
  const qTokens = q.split(/\s+/).filter(Boolean);
  return qTokens.every((qt) =>
    tokens.some((tok) => tok.includes(qt) || (qt.length >= 4 && levenshtein(tok.slice(0, qt.length + 1), qt) <= 1))
  );
}

export function csvCell(value: unknown): string {
  const s = value === null || value === undefined ? "" : String(value);
  const safe = /^[=+\-@]/.test(s) ? "'" + s : s;
  return `"${safe.replaceAll('"', '""')}"`;
}

export function triggerDownload(blob: Blob, filename: string): void {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}

export function exportRowsCsv(
  rows: Record<string, unknown>[],
  columns: { key: string; label: string }[],
  filename: string,
  keepLeadingZeros = true
): void {
  const header = columns.map((c) => csvCell(c.label)).join(",");
  const body = rows.map((row) =>
    columns
      .map((c) => {
        const val = row[c.key];
        const s = val === null || val === undefined ? "" : String(val);
        // Preserve leading zeros in spreadsheet apps when requested (e.g. "00123")
        const formatted = keepLeadingZeros && /^0\d+$/.test(s) ? `="${s}"` : s;
        return formatted.startsWith('="') ? formatted : csvCell(formatted);
      })
      .join(",")
  );
  // UTF-8 BOM guarantees Indian and other non-Latin scripts open cleanly in Excel.
  triggerDownload(new Blob(["\uFEFF" + [header, ...body].join("\r\n")], { type: "text/csv;charset=utf-8" }), filename);
}

function escapeXml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

/** Real Excel SpreadsheetML XML export with UTF-8 multi-script support and text formatting for leading zeros. */
export function exportRowsExcel(
  rows: Record<string, unknown>[],
  columns: { key: string; label: string }[],
  filename: string,
  sheetName = "Quiet Hours"
): void {
  const headCells = columns.map((c) => `<Cell><Data ss:Type="String">${escapeXml(c.label)}</Data></Cell>`).join("");
  const dataRows = rows
    .map(
      (r) =>
        "<Row>" +
        columns
          .map((c) => {
            const raw = r[c.key] === null || r[c.key] === undefined ? "" : String(r[c.key]);
            const isNum = /^\d+(\.\d+)?$/.test(raw) && !/^0\d+$/.test(raw);
            return isNum
              ? `<Cell><Data ss:Type="Number">${escapeXml(raw)}</Data></Cell>`
              : `<Cell ss:StyleID="text"><Data ss:Type="String">${escapeXml(raw)}</Data></Cell>`;
          })
          .join("") +
        "</Row>"
    )
    .join("");
  const xml =
    `<?xml version="1.0" encoding="UTF-8"?>` +
    `<?mso-application progid="Excel.Sheet"?>` +
    `<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">` +
    `<Styles><Style ss:ID="text"><NumberFormat ss:Format="@"/></Style></Styles>` +
    `<Worksheet ss:Name="${escapeXml(sheetName.slice(0, 31))}"><Table>` +
    `<Row>${headCells}</Row>${dataRows}</Table></Worksheet></Workbook>`;
  triggerDownload(
    new Blob(["\uFEFF" + xml], { type: "application/vnd.ms-excel;charset=utf-8" }),
    filename.endsWith(".xls") ? filename : `${filename}.xls`
  );
}

export function exportJsonBackup(payload: unknown, filename: string): void {
  triggerDownload(new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" }), filename);
}

export function applyDateExportFormat(value: unknown, prefs: Prefs): string {
  if (!value) return "Not provided";
  const s = String(value);
  if (/^\d{4}-\d{2}-\d{2}/.test(s)) return formatDate(s, prefs.dateFormat, prefs.timeZone);
  return s;
}
