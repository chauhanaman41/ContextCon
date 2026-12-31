import { Suspense } from "react";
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
        <div className="kicker">CREATE ACCOUNT</div>
        <h1>Start your workspace</h1>
        <p>Use every tool in your own workspace or join a team by invitation.</p>
        <Suspense fallback={<div className="authFallback">Loading sign-up…</div>}>
          <SignUp
            path="/sign-up"
            routing="path"
            signInUrl="/sign-in"
            fallbackRedirectUrl="/tool"
          />
        </Suspense>
      </div>
    </div>
  );
}
