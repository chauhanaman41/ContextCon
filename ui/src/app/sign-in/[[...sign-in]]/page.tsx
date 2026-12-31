import { Suspense } from "react";
import Link from "next/link";
import { SignIn } from "@clerk/nextjs";
import { Valley } from "@/components/valley";
import { Wordmark } from "@/components/site-nav";

export default function SignInPage() {
  return (
    <div className="welcome">
      <aside className="welcomeArt">
        <Valley />
        <Wordmark />
        <h1>
          Space for
          <br />
          the <em>right</em>
          <br />
          conversation.
        </h1>
      </aside>
      <div className="authPanel doc-fade-in">
        <nav aria-label="Breadcrumb" className="qh-breadcrumb">
          <Link href="/">Home</Link> / <b>Sign in</b>
        </nav>
        <div className="kicker">SIGN IN</div>
        <h1>Welcome back</h1>
        <p>Sign in with your password, password manager or one-time email code to open your private workspace.</p>
        <Suspense fallback={<div className="authFallback">Loading sign-in…</div>}>
          <SignIn
            path="/sign-in"
            routing="path"
            signUpUrl="/sign-up"
            fallbackRedirectUrl="/tool"
          />
        </Suspense>
        <small className="qh-help">
          Locked out or forgot your password? Use “Forgot password” above, or try{" "}
          <Link href="/practice" className="rowLink">Practice mode</Link> without signing in.
        </small>
      </div>
    </div>
  );
}
