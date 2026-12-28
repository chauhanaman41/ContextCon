import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  Database,
  GitBranch,
  Lock,
  Scale,
  ShieldAlert,
  SlidersHorizontal,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

const FLOW_STEPS = [
  {
    icon: Database,
    title: "3 Isolated Datapacks",
    body: "brand-playbooks-dp (Viewer), raw-tickets-dp (Owner-only), and campaign-ops-dp (shared state + AMP Postgres).",
  },
  {
    icon: Scale,
    title: "5 Bounded Agents",
    body: "promo, onboarding, winback, and support_nurture bid with typed claims; analyst queries treatment aggregates only.",
  },
  {
    icon: Lock,
    title: "Deterministic Arbiter",
    body: "Weekly 2.0-unit budget, channel costs, typed grounding gate, fail-closed 800 ms guard, and 10 outcome codes.",
  },
  {
    icon: GitBranch,
    title: "Revocable Learning",
    body: "Human-reviewed structured lessons with 4 rejection codes, one-hop revocation, and customer forget tombstones.",
  },
];

const EXPERIMENTS = [
  {
    id: "E1 · Primary",
    title: "Learning Lift",
    formula: "Cycle 2 Memory-ON minus Memory-OFF on 450 treatment customers (20 seeds)",
    value: "<MEASURED: E1_LEARNING_LIFT>",
  },
  {
    id: "E2 · Campaign",
    title: "Campaign Net Lift",
    formula: "Treatment minus holdout conversion rate within Memory-ON arm",
    value: "<MEASURED: E2_CAMPAIGN_LIFT>",
  },
  {
    id: "E3 · Governance",
    title: "Leak & Token Overhead",
    formula: "Claim leak rate, PII canary rate, and prompt token ratio vs baseline",
    value: "<MEASURED: E3_GOVERNANCE>",
  },
  {
    id: "E4 · Safety",
    title: "Lesson Poisoning Rate",
    formula: "Active Cycle 2 lessons with true uplift <= 0 divided by active lessons",
    value: "<MEASURED: E4_POISONING_RATE>",
  },
];

export default function HomePage() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6">
      <section className="mx-auto max-w-3xl text-center">
        <div className="mb-4 flex items-center justify-center gap-2">
          <Badge variant="success">ContextCon Challenge 04</Badge>
          <Badge variant="outline">Open Inputs · Zero Fabricated Results</Badge>
        </div>
        <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
          Attention arbitration for agentic marketing teams
        </h1>
        <p className="mt-5 text-base leading-7 text-muted-foreground">
          Static frequency caps run first-come, first-served. Quiet Hours treats weekly customer
          attention as a scarce budget that four bidding agents compete for while a fifth studies
          treatment outcomes. Deterministic services verify typed claims, enforce fail-closed
          policy before simulated dispatch, and govern shared lessons through Meko Cloud.
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Button asChild size="lg">
            <Link href="/tool">
              <SlidersHorizontal className="h-4 w-4" />
              Open Control Room
              <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
          <Button asChild variant="outline" size="lg">
            <Link href="/docs">
              <BookOpen className="h-4 w-4" />
              Read Documentation
            </Link>
          </Button>
        </div>
      </section>

      <section className="mt-16 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {FLOW_STEPS.map((step) => {
          const Icon = step.icon;
          return (
            <Card key={step.title}>
              <CardHeader>
                <span className="mb-2 flex h-9 w-9 items-center justify-center rounded-lg bg-accent text-accent-foreground">
                  <Icon className="h-4 w-4" />
                </span>
                <CardTitle>{step.title}</CardTitle>
                <CardDescription className="text-xs leading-5">{step.body}</CardDescription>
              </CardHeader>
            </Card>
          );
        })}
      </section>

      <section className="mt-16">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Evaluation Framework</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Four experiments across 20 seeds (101–120), 500 customers (450 treatment / 50 holdout).
              No numbers are shown until live Meko Cloud runs complete.
            </p>
          </div>
          <Badge variant="warning">[Not measured — awaiting Meko Cloud]</Badge>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {EXPERIMENTS.map((exp) => (
            <Card key={exp.id}>
              <CardHeader className="pb-2">
                <span className="font-mono text-[11px] font-medium text-primary">{exp.id}</span>
                <CardTitle>{exp.title}</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-xs leading-5 text-muted-foreground">{exp.formula}</p>
                <div className="rounded-md border bg-muted/50 px-2.5 py-2 font-mono text-[11px] text-foreground">
                  {exp.value}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      <section className="mt-16">
        <Alert variant="warning">
          <div className="flex items-start gap-3">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <AlertTitle>Honest System Limits</AlertTitle>
              <AlertDescription className="mt-2 grid gap-2 sm:grid-cols-2">
                <p>
                  <strong>Declared-claims-only gate:</strong> Checks only typed claims in the bid
                  artifact; does not detect undeclared false statements in free text.
                </p>
                <p>
                  <strong>Training-data limit:</strong> Revocation covers tracked operational
                  knowledge, never parameters absorbed by a model during pre-training.
                </p>
                <p>
                  <strong>Retrieval-time removal:</strong> Active status is authoritative in AMP
                  Postgres. Remote vector search may return demoted text; code filters it out.
                </p>
                <p>
                  <strong>Simulated metrics:</strong> Every generated outcome uses a published
                  synthetic model and carries the label [Simulated].
                </p>
              </AlertDescription>
            </div>
          </div>
        </Alert>
      </section>
    </div>
  );
}
