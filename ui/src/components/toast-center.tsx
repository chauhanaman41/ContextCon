"use client";

import { AlertCircle, CheckCircle2, Copy, Info, RotateCcw, WifiOff, X } from "lucide-react";
import { usePrefs } from "./prefs-provider";
import { useDict } from "@/lib/i18n";

export function ToastCenter() {
  const { toasts, dismissToast, online, prefs, pushToast } = usePrefs();
  const dict = useDict(prefs.lang);

  return (
    <>
      {!online && (
        <div className="qh-offline-banner" role="alert">
          <WifiOff size={16} aria-hidden />
          <span>{dict.offlineMsg}</span>
        </div>
      )}

      <div className="qh-toast-stack" aria-live="polite" aria-atomic="false">
        {toasts.map((t) => {
          const Icon =
            t.severity === "success" ? CheckCircle2 :
            t.severity === "error" || t.severity === "warning" ? AlertCircle : Info;
          return (
            <div key={t.id} className={`qh-toast qh-toast-${t.severity}`} role={t.severity === "error" ? "alert" : "status"}>
              <Icon size={17} aria-hidden />
              <div className="qh-toast-copy">
                <b>{t.title}</b>
                {t.body && <small>{t.body}</small>}
                {t.errorRef && <small>Reference code: <code>{t.errorRef}</code></small>}
                <div className="chipRow">
                  {t.onUndo && (
                    <button type="button" className="chipBtn" onClick={() => { t.onUndo?.(); dismissToast(t.id); }}>
                      <RotateCcw size={12} /> {t.undoLabel || "Undo"}
                    </button>
                  )}
                  {t.onRetry && (
                    <button type="button" className="chipBtn" onClick={() => { t.onRetry?.(); dismissToast(t.id); }}>
                      Retry
                    </button>
                  )}
                  {t.errorRef && (
                    <button
                      type="button"
                      className="chipBtn"
                      onClick={() => {
                        void navigator.clipboard?.writeText(`Error ref: ${t.errorRef}\n${t.title}\n${t.body || ""}`);
                        pushToast({ title: "Error details copied", severity: "info" });
                      }}
                    >
                      <Copy size={12} /> Copy report
                    </button>
                  )}
                </div>
              </div>
              <button type="button" className="iconBtn" aria-label="Dismiss notification" onClick={() => dismissToast(t.id)}>
                <X size={14} />
              </button>
            </div>
          );
        })}
      </div>
    </>
  );
}
