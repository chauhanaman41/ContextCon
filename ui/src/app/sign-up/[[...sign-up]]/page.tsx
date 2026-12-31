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
        <p>Your account becomes the owner with all five roles. Inviting teammates is optional.</p>
        <Suspense fallback={<div className="authFallback">Loading sign-up…</div>}>
          <SignUp
            path="/sign-up"
            routing="path"
            signInUrl="/sign-in"
            forceRedirectUrl="/tool"
          />
        </Suspense>
      </div>
    </div>
  );
}
