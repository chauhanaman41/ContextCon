import { Suspense } from "react";
import Link from "next/link";
import { SignUp } from "@clerk/nextjs";
import { Valley } from "@/components/valley";
import { Wordmark } from "@/components/site-nav";

export default function SignUpPage() {
  return (
    <div className="welcome">
      <aside className="welcomeArt">
        <Valley />
        <Wordmark />
        <h1>
          Your team,
          <br />
          or <em>just you.</em>
        </h1>
      </aside>
      <div className="authPanel doc-fade-in">
        <nav aria-label="Breadcrumb" className="qh-breadcrumb">
          <Link href="/">Home</Link> / <b>Create account</b>
        </nav>
        <div className="kicker">CREATE ACCOUNT</div>
        <h1>Start your workspace</h1>
        <p>Your account becomes the workspace owner with all five tools. Inviting teammates is optional.</p>
        <div className="statusBanner" role="note">
          <small><b>Password guidance:</b> Use at least 15 characters (a short phrase works best). Password managers and pasting are fully supported.</small>
        </div>
        <Suspense fallback={<div className="authFallback">Loading sign-up…</div>}>
          <SignUp
            path="/sign-up"
            routing="path"
            signInUrl="/sign-in"
            fallbackRedirectUrl="/tool"
          />
        </Suspense>
        <small className="qh-help">
          Want to look around first? <Link href="/practice" className="rowLink">Open Practice mode</Link>.
        </small>
      </div>
    </div>
  );
}
