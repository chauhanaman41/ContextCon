import { NextResponse } from "next/server";
import { clerkMiddleware, createRouteMatcher } from "@clerk/nextjs/server";

const isProtectedRoute = createRouteMatcher([
  "/tool(.*)",
  "/invite(.*)",
]);

const protectWithClerk = clerkMiddleware(async (auth, req) => {
  if (isProtectedRoute(req)) {
    await auth.protect();
  }
}, { signInUrl: "/sign-in", signUpUrl: "/sign-up" });

// The headless operator UI is for local development only.
export default process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY
  ? protectWithClerk
  : function localOnly(request: Request) {
      const host = new URL(request.url).hostname;
      return ["localhost","127.0.0.1"].includes(host)
        ? NextResponse.next()
        : new NextResponse("Clerk configuration required", { status: 503 });
    };

export const config = {
  matcher: [
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    "/(api|trpc)(.*)",
  ],
};
