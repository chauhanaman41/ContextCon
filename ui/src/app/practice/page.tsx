import { Suspense } from "react";
import { PracticeSandbox } from "@/components/practice-sandbox";

export const dynamic = "force-dynamic";

export default async function PracticePage({ searchParams }: { searchParams: Promise<{ mode?: string }> }) {
  const sp = await searchParams;
  return (
    <Suspense fallback={<div className="wrap chapter"><p>Opening practice sandbox…</p></div>}>
      <PracticeSandbox startBlank={sp.mode === "blank"} />
    </Suspense>
  );
}
