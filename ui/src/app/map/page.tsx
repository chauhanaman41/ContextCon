import Link from "next/link";
import { ArrowUpRight, Compass } from "lucide-react";
import { APP_MAP_SECTIONS } from "@/lib/help-content";

export default function AppMapPage() {
  return (
    <section className="wrap chapter product doc-fade-in">
      <nav aria-label="Breadcrumb" className="qh-breadcrumb">
        <Link href="/">Home</Link> / <b>App map</b>
      </nav>
      <div className="kicker"><Compass size={13} /> VISUAL DIRECTORY</div>
      <h2>Every section of <em>Quiet Hours.</em></h2>
      <p>Use this map to jump directly to any task, report, guide or setting — including which role can view each area.</p>

      <div className="qh-stack" style={{ marginTop: 24 }}>
        {APP_MAP_SECTIONS.map((sec) => (
          <section key={sec.group} className="panel" style={{ margin: 0 }}>
            <h3>{sec.group}</h3>
            <div className="qh-map-grid">
              {sec.items.map((item) => (
                <Link key={item.href} href={item.href} className="qh-map-card">
                  <div className="sectionTitle" style={{ marginBottom: 6 }}>
                    <b>{item.name}</b>
                    <ArrowUpRight size={15} />
                  </div>
                  <span className="tag good">{item.role}</span>
                  <small style={{ marginTop: 8 }}>{item.desc}</small>
                </Link>
              ))}
            </div>
          </section>
        ))}
      </div>
    </section>
  );
}
