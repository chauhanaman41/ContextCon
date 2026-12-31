import { Suspense } from "react";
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
        <div className="kicker">SIGN IN</div>
        <h1>Welcome back</h1>
        <p>Sign in to open your private Quiet Hours workspace or accept a teammate invitation.</p>
        <Suspense fallback={<div className="authFallback">Loading sign-in…</div>}>
          <SignIn
            path="/sign-in"
            routing="path"
            signUpUrl="/sign-up"
            fallbackRedirectUrl="/tool"
          />
        </Suspense>
      </div>
    </div>
  );
}
