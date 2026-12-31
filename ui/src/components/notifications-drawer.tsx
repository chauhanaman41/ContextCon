"use client";

import Link from "next/link";
import { Bell, CheckCheck, Clock, Trash2, X } from "lucide-react";
import { usePrefs } from "./prefs-provider";
import { formatDate } from "@/lib/format";

export function NotificationsDrawer() {
  const {
    notifsOpen,
    setNotifsOpen,
    notifications,
    unreadCount,
    markAllRead,
    markRead,
    snoozeNotification,
    clearNotifications,
    addNotification,
    prefs,
    pushToast,
  } = usePrefs();

  if (!notifsOpen) return null;

  return (
    <div
      className="qh-drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Notification centre"
      onClick={(e) => { if (e.target === e.currentTarget) setNotifsOpen(false); }}
    >
      <aside className="qh-drawer doc-fade-in">
        <header className="qh-drawer-head">
          <div>
            <span className="kicker">NOTIFICATIONS</span>
            <h2><Bell size={18} style={{ display: "inline", marginRight: 6 }} /> Updates {unreadCount > 0 ? `(${unreadCount})` : ""}</h2>
          </div>
          <button type="button" className="iconBtn" aria-label="Close notifications" onClick={() => setNotifsOpen(false)}>
            <X size={16} />
          </button>
        </header>

        <div className="qh-drawer-body qh-stack">
          <div className="chipRow">
            <button type="button" className="chipBtn" disabled={unreadCount === 0} onClick={markAllRead}>
              <CheckCheck size={13} /> Mark all as read
            </button>
            <button
              type="button"
              className="chipBtn"
              onClick={() => {
                addNotification({
                  title: "Test notification",
                  body: `Quiet hours set to ${prefs.notifPrefs.quietStart}–${prefs.notifPrefs.quietEnd}.`,
                  severity: "info",
                  kind: "system",
                });
                pushToast({ title: "Test notification added", severity: "success" });
              }}
            >
              Send test notice
            </button>
            {notifications.length > 0 && (
              <button type="button" className="chipBtn" onClick={clearNotifications}>
                <Trash2 size={13} /> Clear history
              </button>
            )}
          </div>

          <small className="qh-help">
            Quiet defaults are active ({prefs.notifPrefs.quietStart}–{prefs.notifPrefs.quietEnd}). Critical alerts always appear immediately.
          </small>

          {notifications.length === 0 ? (
            <div className="empty">
              <Bell size={28} />
              <h3>You’re all caught up</h3>
              <p>Important job results, invites and reminders will appear here.</p>
            </div>
          ) : (
            notifications.map((n) => (
              <article key={n.id} className={`qh-info-card qh-notif qh-notif-${n.severity}` + (n.read ? " read" : "")}>
                <div className="sectionTitle">
                  <span className={"tag" + (n.severity === "success" ? " good" : "")}>
                    {n.severity === "critical" ? "Critical" : n.severity === "warning" ? "Warning" : n.severity === "success" ? "Done" : "Update"}
                  </span>
                  <small>{formatDate(n.createdAt, prefs.dateFormat, prefs.timeZone, true)}</small>
                </div>
                <h3>{n.title}</h3>
                <p>{n.body}</p>
                <div className="chipRow">
                  {n.href && (
                    <Link href={n.href} className="chipBtn" onClick={() => { markRead(n.id); setNotifsOpen(false); }}>
                      Open item
                    </Link>
                  )}
                  {!n.read && (
                    <button type="button" className="chipBtn" onClick={() => markRead(n.id)}>
                      Mark read
                    </button>
                  )}
                  <button type="button" className="chipBtn" onClick={() => snoozeNotification(n.id, 60)}>
                    <Clock size={12} /> Snooze 1h
                  </button>
                </div>
              </article>
            ))
          )}
        </div>
      </aside>
    </div>
  );
}
