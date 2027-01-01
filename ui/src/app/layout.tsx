import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono, Newsreader } from "next/font/google";
import { ClerkProvider } from "@clerk/nextjs";
import { shadcn } from "@clerk/ui/themes";
import { SiteNav } from "@/components/site-nav";
import { PrefsProvider } from "@/components/prefs-provider";
import { CommandPalette } from "@/components/command-palette";
import { HelpDrawer } from "@/components/help-drawer";
import { SettingsDrawer } from "@/components/settings-drawer";
import { NotificationsDrawer } from "@/components/notifications-drawer";
import { ToastCenter } from "@/components/toast-center";
import { OnboardingTour } from "@/components/onboarding-tour";
import "./globals.css";
import "./product.css";
import "./studio.css";
import "./workroom.css";
const display = Newsreader({subsets:["latin"],weight:"500",variable:"--font-display"});

const inter = Inter({ subsets: ["latin"], variable: "--font-sans" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "Quiet Hours · Customer contact planning",
  description:
    "Plan respectful customer outreach around consent, open support tickets and team priorities.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  // Never disable pinch zoom for accessibility.
  userScalable: true,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);
  const shell = (
    <PrefsProvider>
      <a href="#main-content" className="qh-skip-link">
        Skip to main content
      </a>
      <SiteNav />
      <main id="main-content" tabIndex={-1}>
        {children}
      </main>
      <CommandPalette />
      <HelpDrawer />
      <SettingsDrawer />
      <NotificationsDrawer />
      <OnboardingTour />
      <ToastCenter />
    </PrefsProvider>
  );

  return (
    <html lang="en" className={`${inter.variable} ${mono.variable} ${display.variable}`} suppressHydrationWarning>
      <body className="min-h-screen font-sans">
        {clerkEnabled ? (
          <ClerkProvider
            signInUrl="/sign-in"
            signUpUrl="/sign-up"
            appearance={{
              theme: shadcn,
              variables: {
                colorPrimary: "#5042a7",
                colorBackground: "#ffffff",
                colorForeground: "#242342",
                borderRadius: "0.75rem",
              },
            }}
          >
            {shell}
          </ClerkProvider>
        ) : (
          shell
        )}
      </body>
    </html>
  );
}
