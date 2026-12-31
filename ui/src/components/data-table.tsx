"use client";

import { useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Columns,
  Download,
  Filter,
  LayoutGrid,
  Printer,
  RotateCcw,
  Search,
  Table2,
  X,
} from "lucide-react";
import { usePrefs } from "./prefs-provider";
import { exportRowsCsv, exportRowsExcel, fuzzyMatch, formatNumber } from "@/lib/format";

export type ColumnDef<T extends Record<string, unknown>> = {
  key: string;
  label: string;
  defaultVisible?: boolean;
  numeric?: boolean;
  render?: (value: unknown, row: T) => React.ReactNode;
  exportValue?: (row: T) => string | number;
};

type RichDataTableProps<T extends Record<string, unknown>> = {
  scopeKey: string;
  title: string;
  rows: T[];
  rowId: (row: T) => string;
  columns: ColumnDef<T>[];
  filterField?: string;
  filterLabel?: string;
  formatFilterValue?: (v: string) => string;
  readySearches?: { label: string; query: string; filter: string }[];
  hiddenNote?: string;
  searchPlaceholder?: string;
  onRowClick?: (row: T) => void;
  rowActions?: (row: T) => React.ReactNode;
  bulkActions?: (selected: T[], clear: () => void) => React.ReactNode;
  onCreateMissing?: (suggestedId: string) => void;
  sensitiveExportWarning?: string;
};

export function RichDataTable<T extends Record<string, unknown>>({
  scopeKey,
  title,
  rows,
  rowId,
  columns,
  filterField,
  filterLabel = "Status",
  formatFilterValue = (v) => v,
  readySearches = [],
  hiddenNote,
  searchPlaceholder = "Search by ID, word or partial match…",
  onRowClick,
  rowActions,
  bulkActions,
  onCreateMissing,
  sensitiveExportWarning,
}: RichDataTableProps<T>) {
  const { prefs, updatePrefs, pushToast } = usePrefs();
  const defaultOrder = useMemo(() => columns.map((c) => c.key), [columns]);
  const defaultVisible = useMemo(
    () => columns.filter((c) => c.defaultVisible !== false).map((c) => c.key),
    [columns]
  );

  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("All");
  const [groupBy, setGroupBy] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [advField, setAdvField] = useState(columns[0]?.key || "");
  const [advOp, setAdvOp] = useState<"contains" | "equals" | "not_equals">("contains");
  const [advVal, setAdvVal] = useState("");
  const [sortKey, setSortKey] = useState(columns[0]?.key || "");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(10);
  const [viewMode, setViewMode] = useState<"table" | "cards">("table");
  const [colOrder, setColOrder] = useState<string[]>(defaultOrder);
  const [visibleCols, setVisibleCols] = useState<string[]>(defaultVisible);
  const [colWidths, setColWidths] = useState<Record<string, number>>({});
  const [showColMenu, setShowColMenu] = useState(false);
  const [showExport, setShowExport] = useState(false);
  const [exportCols, setExportCols] = useState<string[]>(defaultOrder);
  const [exportFormat, setExportFormat] = useState<"csv" | "xls" | "print">("csv");
  const [exportFilteredOnly, setExportFilteredOnly] = useState(true);
  const [keepZeros, setKeepZeros] = useState(true);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [saveName, setSaveName] = useState("");

  const orderedCols = useMemo(() => {
    const map = new Map(columns.map((c) => [c.key, c]));
    return colOrder
      .filter((k) => visibleCols.includes(k) && map.has(k))
      .map((k) => map.get(k)!);
  }, [columns, colOrder, visibleCols]);

  const filterValues = useMemo(() => {
    if (!filterField) return ["All"];
    const uniq = Array.from(new Set(rows.map((r) => String(r[filterField] ?? "Not provided"))));
    return ["All", ...uniq.sort()];
  }, [rows, filterField]);

  const filtered = useMemo(() => {
    return rows.filter((row) => {
      if (filterField && filter !== "All" && String(row[filterField] ?? "Not provided") !== filter) {
        return false;
      }
      if (query.trim()) {
        const hay = columns.map((c) => String(row[c.key] ?? "")).join(" ");
        if (!fuzzyMatch(hay, query)) return false;
      }
      if (advVal.trim() && advField) {
        const cell = String(row[advField] ?? "").toLowerCase();
        const target = advVal.trim().toLowerCase();
        if (advOp === "contains" && !cell.includes(target)) return false;
        if (advOp === "equals" && cell !== target) return false;
        if (advOp === "not_equals" && cell === target) return false;
      }
      return true;
    });
  }, [rows, filterField, filter, query, columns, advField, advOp, advVal]);

  const sorted = useMemo(() => {
    const copy = [...filtered];
    const colDef = columns.find((c) => c.key === sortKey);
    copy.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      const cmp = colDef?.numeric
        ? Number(av ?? 0) - Number(bv ?? 0)
        : String(av ?? "").localeCompare(String(bv ?? ""), undefined, { numeric: true, sensitivity: "base" });
      return sortDir === "asc" ? cmp : -cmp;
    });
    return copy;
  }, [filtered, sortKey, sortDir, columns]);

  const totalPages = Math.max(1, Math.ceil(sorted.length / perPage));
  const safePage = Math.min(page, totalPages);
  const pageRows = sorted.slice((safePage - 1) * perPage, safePage * perPage);

  const grouped = useMemo(() => {
    if (!groupBy) return [{ key: "", items: pageRows }];
    const map = new Map<string, T[]>();
    for (const r of pageRows) {
      const g = String(r[groupBy] ?? "Not provided");
      if (!map.has(g)) map.set(g, []);
      map.get(g)!.push(r);
    }
    return Array.from(map.entries()).map(([key, items]) => ({ key, items }));
  }, [groupBy, pageRows]);

  const savedForScope = prefs.savedSearches.filter((s) => s.scope === scopeKey);
  const selectedRows = useMemo(() => rows.filter((r) => selectedIds.has(rowId(r))), [rows, selectedIds, rowId]);

  function toggleSort(key: string) {
    if (sortKey === key) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else { setSortKey(key); setSortDir("asc"); }
  }

  function moveCol(key: string, dir: -1 | 1) {
    setColOrder((prev) => {
      const idx = prev.indexOf(key);
      const nextIdx = idx + dir;
      if (idx < 0 || nextIdx < 0 || nextIdx >= prev.length) return prev;
      const copy = [...prev];
      [copy[idx], copy[nextIdx]] = [copy[nextIdx], copy[idx]];
      return copy;
    });
  }

  function clearAllFilters() {
    setQuery("");
    setFilter("All");
    setAdvVal("");
    setGroupBy("");
    setPage(1);
  }

  function saveCurrentSearch() {
    const label = saveName.trim() || `${filter === "All" ? "All" : formatFilterValue(filter)} · ${query.trim() || "search"}`;
    const next = [
      { id: crypto.randomUUID(), name: label, scope: scopeKey, query, filter, createdAt: new Date().toISOString() },
      ...prefs.savedSearches,
    ].slice(0, 12);
    updatePrefs({ savedSearches: next });
    setSaveName("");
    pushToast({ title: `Saved search “${label}”`, severity: "success" });
  }

  function runExport() {
    const src = exportFilteredOnly ? sorted : rows;
    const cols = columns.filter((c) => exportCols.includes(c.key));
    if (!cols.length) {
      pushToast({ title: "Select at least one column to export", severity: "warning" });
      return;
    }
    const stamp = new Date().toISOString().slice(0, 10);
    const fname = `quiet-hours-${scopeKey}-${stamp}`;
    if (exportFormat === "print") {
      setShowExport(false);
      setTimeout(() => window.print(), 100);
      pushToast({ title: "Print view opened", severity: "info" });
      return;
    }
    const mapped = src.map((r) => {
      const out: Record<string, unknown> = {};
      for (const c of cols) out[c.key] = c.exportValue ? c.exportValue(r) : r[c.key] ?? "Not provided";
      return out;
    });
    if (exportFormat === "csv") exportRowsCsv(mapped, cols, `${fname}.csv`, keepZeros);
    else exportRowsExcel(mapped, cols, `${fname}.xls`, title);
    setShowExport(false);
    pushToast({ title: `Download completed (${src.length} rows)`, body: `${fname}.${exportFormat}`, severity: "success" });
  }

  const activeChips: { label: string; clear: () => void }[] = [];
  if (query.trim()) activeChips.push({ label: `Search contains “${query.trim()}”`, clear: () => setQuery("") });
  if (filterField && filter !== "All") activeChips.push({ label: `${filterLabel} is ${formatFilterValue(filter)}`, clear: () => setFilter("All") });
  if (advVal.trim()) {
    const lbl = columns.find((c) => c.key === advField)?.label || advField;
    activeChips.push({ label: `${lbl} ${advOp.replace("_", " ")} “${advVal.trim()}”`, clear: () => setAdvVal("") });
  }

  return (
    <div className="qh-table-wrap-outer">
      {/* Toolbar */}
      <div className="qh-table-toolbar">
        <div className="search" style={{ flex: 1, minWidth: 220 }}>
          <Search size={17} aria-hidden="true" />
          <input
            type="search"
            aria-label={`Search ${title}`}
            placeholder={searchPlaceholder}
            value={query}
            onChange={(e) => { setQuery(e.target.value); setPage(1); }}
          />
          {filterField && (
            <select
              aria-label={`Filter by ${filterLabel}`}
              value={filter}
              onChange={(e) => { setFilter(e.target.value); setPage(1); }}
            >
              {filterValues.map((v) => (
                <option key={v} value={v}>{v === "All" ? `All ${filterLabel.toLowerCase()}` : formatFilterValue(v)}</option>
              ))}
            </select>
          )}
        </div>

        <div className="chipRow" style={{ margin: 0 }}>
          <button type="button" className={"chipBtn" + (showAdvanced ? " selected" : "")} onClick={() => setShowAdvanced((s) => !s)}>
            <Filter size={13} /> More filters
          </button>
          <button type="button" className="chipBtn" onClick={() => setViewMode((v) => (v === "table" ? "cards" : "table"))}>
            {viewMode === "table" ? <><LayoutGrid size={13} /> Card view</> : <><Table2 size={13} /> Table view</>}
          </button>
          <button type="button" className="chipBtn" onClick={() => setShowColMenu((s) => !s)}>
            <Columns size={13} /> Columns
          </button>
          <button type="button" className="chipBtn" onClick={() => window.print()}>
            <Printer size={13} /> Print
          </button>
          <button type="button" className="chipBtn" onClick={() => setShowExport(true)}>
            <Download size={13} /> Export
          </button>
        </div>
      </div>

      {/* Ready-made & saved searches */}
      {(readySearches.length > 0 || savedForScope.length > 0) && (
        <div className="chipRow" aria-label="Ready-made and saved searches">
          {readySearches.map((rs) => (
            <button key={rs.label} type="button" className="chipBtn" onClick={() => { setQuery(rs.query); setFilter(rs.filter); setPage(1); }}>
              {rs.label}
            </button>
          ))}
          {savedForScope.map((ss) => (
            <button key={ss.id} type="button" className="chipBtn selected" onClick={() => { setQuery(ss.query); setFilter(ss.filter); setPage(1); }}>
              <Bookmark size={12} /> {ss.name}
            </button>
          ))}
        </div>
      )}

      {/* Advanced sentence filter */}
      {showAdvanced && (
        <div className="qh-adv-bar">
          <div className="qh-sentence-filter">
            <span>Show rows where</span>
            <select value={advField} onChange={(e) => setAdvField(e.target.value)} aria-label="Filter field">
              {columns.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
            <select value={advOp} onChange={(e) => setAdvOp(e.target.value as typeof advOp)} aria-label="Filter condition">
              <option value="contains">contains</option>
              <option value="equals">is exactly</option>
              <option value="not_equals">is not</option>
            </select>
            <input type="text" value={advVal} onChange={(e) => { setAdvVal(e.target.value); setPage(1); }} placeholder="value…" aria-label="Filter value" />
            <span>· Group by</span>
            <select value={groupBy} onChange={(e) => setGroupBy(e.target.value)} aria-label="Group rows by">
              <option value="">None</option>
              {columns.filter((c) => !c.numeric).map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
          </div>
          <div className="chipRow">
            <input type="text" value={saveName} onChange={(e) => setSaveName(e.target.value)} placeholder="Name this search…" aria-label="Saved search name" className="qh-mini-input" />
            <button type="button" className="chipBtn" onClick={saveCurrentSearch}><Bookmark size={12} /> Save search</button>
          </div>
        </div>
      )}

      {/* Column picker / reorder / resize */}
      {showColMenu && (
        <div className="qh-adv-bar">
          <div className="sectionTitle">
            <b>Choose &amp; reorder columns</b>
            <button type="button" className="chipBtn" onClick={() => { setColOrder(defaultOrder); setVisibleCols(defaultVisible); setColWidths({}); }}>
              <RotateCcw size={12} /> Reset columns
            </button>
          </div>
          <div className="qh-col-list">
            {colOrder.map((key, idx) => {
              const col = columns.find((c) => c.key === key);
              if (!col) return null;
              const vis = visibleCols.includes(key);
              return (
                <div key={key} className="qh-col-item">
                  <label>
                    <input
                      type="checkbox"
                      checked={vis}
                      onChange={(e) =>
                        setVisibleCols((prev) =>
                          e.target.checked ? [...prev, key] : prev.length > 1 ? prev.filter((k) => k !== key) : prev
                        )
                      }
                    />
                    <span>{col.label}</span>
                  </label>
                  <div className="chipRow" style={{ margin: 0 }}>
                    <button type="button" className="iconBtn" aria-label={`Move ${col.label} left`} disabled={idx === 0} onClick={() => moveCol(key, -1)}><ArrowLeft size={12} /></button>
                    <button type="button" className="iconBtn" aria-label={`Move ${col.label} right`} disabled={idx === colOrder.length - 1} onClick={() => moveCol(key, 1)}><ArrowRight size={12} /></button>
                    <input
                      type="range"
                      min={96}
                      max={340}
                      value={colWidths[key] || 150}
                      aria-label={`${col.label} column width`}
                      onChange={(e) => setColWidths((w) => ({ ...w, [key]: Number(e.target.value) }))}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Active filter chips + result count */}
      <div className="qh-table-meta">
        <span>
          Showing <b>{formatNumber(pageRows.length, prefs.numberLocale)}</b> of <b>{formatNumber(sorted.length, prefs.numberLocale)}</b> matching row(s)
          {sorted.length < rows.length && ` (${rows.length - sorted.length} filtered out)`}
        </span>
        {hiddenNote && <small>{hiddenNote}</small>}
        {activeChips.length > 0 && (
          <div className="chipRow" style={{ margin: 0 }}>
            {activeChips.map((chip) => (
              <button key={chip.label} type="button" className="chipBtn selected" onClick={chip.clear}>
                {chip.label} <X size={12} />
              </button>
            ))}
            <button type="button" className="rowLink" onClick={clearAllFilters}>Clear all</button>
          </div>
        )}
      </div>

      {/* Bulk action bar */}
      {bulkActions && selectedRows.length > 0 && (
        <div className="qh-bulk-bar" role="region" aria-label="Bulk actions for selected rows">
          <b>{selectedRows.length} selected</b>
          <div className="chipRow" style={{ margin: 0 }}>
            {bulkActions(selectedRows, () => setSelectedIds(new Set()))}
            <button type="button" className="chipBtn" onClick={() => setSelectedIds(new Set())}>Clear selection</button>
          </div>
        </div>
      )}

      {/* Empty state */}
      {sorted.length === 0 ? (
        <div className="empty">
          <Search size={30} />
          <h3>No matching records</h3>
          <p>Try clearing a filter or checking the spelling of your search.</p>
          <div className="chipRow">
            {activeChips.length > 0 && <button type="button" className="secondary" onClick={clearAllFilters}>Clear all filters</button>}
            {onCreateMissing && (
              <button type="button" className="pill" onClick={() => onCreateMissing(query.trim())}>
                Add “{query.trim() || "new record"}”
              </button>
            )}
          </div>
        </div>
      ) : viewMode === "cards" ? (
        <div className="qh-card-grid">
          {pageRows.map((row) => {
            const id = rowId(row);
            return (
              <article
                key={id}
                className={"qh-row-card" + (selectedIds.has(id) ? " selected" : "")}
                onClick={() => onRowClick?.(row)}
              >
                <div className="sectionTitle">
                  <b>{String(row[orderedCols[0]?.key || columns[0].key] ?? "Not provided")}</b>
                  {bulkActions && (
                    <input
                      type="checkbox"
                      aria-label={`Select ${id}`}
                      checked={selectedIds.has(id)}
                      onClick={(e) => e.stopPropagation()}
                      onChange={(e) => {
                        const next = new Set(selectedIds);
                        if (e.target.checked) next.add(id); else next.delete(id);
                        setSelectedIds(next);
                      }}
                    />
                  )}
                </div>
                <dl>
                  {orderedCols.slice(1).map((c) => (
                    <div key={c.key}>
                      <dt>{c.label}</dt>
                      <dd>{c.render ? c.render(row[c.key], row) : String(row[c.key] ?? "Not provided")}</dd>
                    </div>
                  ))}
                </dl>
                {rowActions && <div onClick={(e) => e.stopPropagation()}>{rowActions(row)}</div>}
              </article>
            );
          })}
        </div>
      ) : (
        <div className="tableScroll qh-rich-scroll">
          <table className="qh-rich-table">
            <thead>
              <tr>
                {bulkActions && (
                  <th style={{ width: 42 }}>
                    <input
                      type="checkbox"
                      aria-label="Select all rows on this page"
                      checked={pageRows.length > 0 && pageRows.every((r) => selectedIds.has(rowId(r)))}
                      onChange={(e) => {
                        const next = new Set(selectedIds);
                        for (const r of pageRows) {
                          if (e.target.checked) next.add(rowId(r)); else next.delete(rowId(r));
                        }
                        setSelectedIds(next);
                      }}
                    />
                  </th>
                )}
                {orderedCols.map((c, idx) => (
                  <th
                    key={c.key}
                    scope="col"
                    className={(idx === 0 ? "qh-sticky-col " : "") + (c.numeric ? "qh-num" : "")}
                    style={colWidths[c.key] ? { minWidth: colWidths[c.key], width: colWidths[c.key] } : undefined}
                  >
                    <button type="button" className="qh-sort-btn" onClick={() => toggleSort(c.key)}>
                      <span>{c.label}</span>
                      {sortKey === c.key && (sortDir === "asc" ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}
                    </button>
                  </th>
                ))}
                {rowActions && <th scope="col">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {grouped.map((g) => (
                <FragmentGroup
                  key={g.key || "all"}
                  groupLabel={g.key}
                  colSpan={orderedCols.length + (bulkActions ? 1 : 0) + (rowActions ? 1 : 0)}
                >
                  {g.items.map((row) => {
                    const id = rowId(row);
                    return (
                      <tr
                        key={id}
                        className={(onRowClick ? "qh-clickable " : "") + (selectedIds.has(id) ? "qh-selected" : "")}
                        onClick={() => onRowClick?.(row)}
                      >
                        {bulkActions && (
                          <td onClick={(e) => e.stopPropagation()}>
                            <input
                              type="checkbox"
                              aria-label={`Select ${id}`}
                              checked={selectedIds.has(id)}
                              onChange={(e) => {
                                const next = new Set(selectedIds);
                                if (e.target.checked) next.add(id); else next.delete(id);
                                setSelectedIds(next);
                              }}
                            />
                          </td>
                        )}
                        {orderedCols.map((c, idx) => {
                          const raw = row[c.key];
                          const text = raw === null || raw === undefined || raw === "" ? "Not provided" : String(raw);
                          return (
                            <td
                              key={c.key}
                              title={text}
                              className={(idx === 0 ? "qh-sticky-col " : "") + (c.numeric ? "qh-num" : "")}
                            >
                              {c.render ? c.render(raw, row) : text}
                            </td>
                          );
                        })}
                        {rowActions && <td onClick={(e) => e.stopPropagation()}>{rowActions(row)}</td>}
                      </tr>
                    );
                  })}
                </FragmentGroup>
              ))}
            </tbody>
            {orderedCols.some((c) => c.numeric) && (
              <tfoot>
                <tr>
                  {bulkActions && <td />}
                  {orderedCols.map((c, idx) => (
                    <td key={c.key} className={c.numeric ? "qh-num" : ""}>
                      {idx === 0 ? <b>Totals</b> : c.numeric ? <b>{formatNumber(sorted.reduce((acc, r) => acc + (Number(r[c.key]) || 0), 0), prefs.numberLocale)}</b> : ""}
                    </td>
                  ))}
                  {rowActions && <td />}
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}

      {/* Pagination */}
      <div className="qh-pagination">
        <label>
          Rows per page{" "}
          <select value={perPage} onChange={(e) => { setPerPage(Number(e.target.value)); setPage(1); }}>
            {[10, 25, 50, 100].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <div className="chipRow" style={{ margin: 0 }}>
          <button type="button" className="iconBtn" aria-label="First page" disabled={safePage <= 1} onClick={() => setPage(1)}><ChevronsLeft size={14} /></button>
          <button type="button" className="iconBtn" aria-label="Previous page" disabled={safePage <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}><ChevronLeft size={14} /></button>
          <span className="qh-page-label">Page {safePage} of {totalPages}</span>
          <button type="button" className="iconBtn" aria-label="Next page" disabled={safePage >= totalPages} onClick={() => setPage((p) => Math.min(totalPages, p + 1))}><ChevronRight size={14} /></button>
          <button type="button" className="iconBtn" aria-label="Last page" disabled={safePage >= totalPages} onClick={() => setPage(totalPages)}><ChevronsRight size={14} /></button>
        </div>
      </div>

      {/* Export dialog */}
      {showExport && (
        <div className="qh-backdrop" role="dialog" aria-modal="true" aria-label="Export options" onClick={(e) => { if (e.target === e.currentTarget) setShowExport(false); }}>
          <div className="qh-tour doc-fade-in">
            <header className="sectionTitle">
              <h2>Export {title}</h2>
              <button type="button" className="iconBtn" aria-label="Close export dialog" onClick={() => setShowExport(false)}><X size={16} /></button>
            </header>
            {sensitiveExportWarning && (
              <div className="statusBanner warn" role="note">
                <small>{sensitiveExportWarning}</small>
              </div>
            )}
            <div className="qh-form" style={{ marginTop: 12 }}>
              <label>Format
                <select value={exportFormat} onChange={(e) => setExportFormat(e.target.value as typeof exportFormat)}>
                  <option value="csv">CSV spreadsheet (UTF-8, multi-script safe)</option>
                  <option value="xls">Excel workbook (.xls, preserves leading zeros)</option>
                  <option value="print">Print / Save as PDF</option>
                </select>
              </label>
              <label className="qh-toggle-row">
                <input type="checkbox" checked={exportFilteredOnly} onChange={(e) => setExportFilteredOnly(e.target.checked)} />
                <span>Export only filtered rows ({sorted.length} of {rows.length})</span>
              </label>
              <label className="qh-toggle-row">
                <input type="checkbox" checked={keepZeros} onChange={(e) => setKeepZeros(e.target.checked)} />
                <span>Keep leading zeros in codes (for example 00104)</span>
              </label>
              <div>
                <small>Choose fields to include:</small>
                <div className="chipRow">
                  {columns.map((c) => {
                    const active = exportCols.includes(c.key);
                    return (
                      <button
                        key={c.key}
                        type="button"
                        className={"chipBtn" + (active ? " selected" : "")}
                        onClick={() => setExportCols((prev) => (active ? prev.filter((k) => k !== c.key) : [...prev, c.key]))}
                      >
                        {c.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
            <footer className="qh-tour-foot">
              <button type="button" className="secondary" onClick={() => setShowExport(false)}>Cancel</button>
              <button type="button" className="pill" onClick={runExport}><Download size={14} /> Download export</button>
            </footer>
          </div>
        </div>
      )}
    </div>
  );
}

function FragmentGroup({ groupLabel, colSpan, children }: { groupLabel: string; colSpan: number; children: React.ReactNode }) {
  return (
    <>
      {groupLabel && (
        <tr className="qh-group-row">
          <td colSpan={colSpan}><b>{groupLabel}</b></td>
        </tr>
      )}
      {children}
    </>
  );
}
