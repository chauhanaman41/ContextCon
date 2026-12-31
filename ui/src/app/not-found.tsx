import Link from "next/link";
import { ArrowLeft, Compass, Home, Sparkles } from "lucide-react";

export default function NotFound() {
  return (
    <section className="wrap chapter product doc-fade-in">
      <div className="kicker">PAGE NOT FOUND</div>
      <h2>We couldn’t find <em>that page.</em></h2>
      <p>
        The link may be out of date or the item may have been removed. Your saved work is safe — choose where to go next.
      </p>
      <div className="inlineActions">
        <Link href="/" className="pill"><Home size={16} /> Go home</Link>
        <Link href="/practice" className="secondary"><Sparkles size={15} /> Try Practice mode</Link>
        <Link href="/map" className="quietLink"><Compass size={15} /> Open app map</Link>
        <Link href="/tool" className="quietLink"><ArrowLeft size={15} /> Back to workspace</Link>
      </div>
    </section>
  );
}
