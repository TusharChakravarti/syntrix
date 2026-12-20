
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Boxes,
  BrainCircuit,
  GitBranch,
  Network,
  Plus,
  ShieldCheck,
  Sparkles,
  Workflow,
  Zap,
} from "lucide-react";

const metrics = [
  {
    label: "Repositories analyzed",
    value: "—",
    note: "Connect a repository to begin",
    icon: GitBranch,
  },
  {
    label: "Symbols indexed",
    value: "—",
    note: "Functions, classes and methods",
    icon: Boxes,
  },
  {
    label: "Dependencies mapped",
    value: "—",
    note: "Confirmed relationships only",
    icon: Network,
  },
  {
    label: "Investigations",
    value: "—",
    note: "Evidence-backed system analysis",
    icon: BrainCircuit,
  },
];

const capabilities = [
  {
    icon: Network,
    title: "Dependency exploration",
    description:
      "Navigate the relationships between files, functions, classes and methods.",
    tag: "Graph intelligence",
    href: "/graph",
  },
  {
    icon: Zap,
    title: "Change impact analysis",
    description:
      "Trace callers and call paths before changing a function or module.",
    tag: "Impact analysis",
    href: "/impact",
  },
  {
    icon: Sparkles,
    title: "System investigations",
    description:
      "Build a clearer picture of unfamiliar code with evidence-linked analysis.",
    tag: "AI investigation",
    href: "/investigations",
  },
];

function SectionHeading({
  eyebrow,
  title,
  action,
}: {
  eyebrow: string;
  title: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="mb-4 flex items-end justify-between gap-4">
      <div>
        <p className="text-[10px] font-semibold uppercase tracking-[0.17em] text-slate-500">
          {eyebrow}
        </p>
        <h2 className="mt-1.5 text-[15px] font-semibold tracking-[-0.025em] text-slate-100">
          {title}
        </h2>
      </div>
      {action}
    </div>
  );
}

export default function OverviewPage() {
  return (
    <div className="space-y-8">
      {/* Page heading */}
      <section className="relative overflow-hidden rounded-2xl border border-white/[0.08] bg-[#101827]">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(70,112,210,0.16),transparent_48%)]" />
        <div className="pointer-events-none absolute inset-0 opacity-[0.16] [background-image:linear-gradient(rgba(148,163,184,0.12)_1px,transparent_1px),linear-gradient(90deg,rgba(148,163,184,0.12)_1px,transparent_1px)] [background-size:34px_34px] [mask-image:linear-gradient(to_left,black,transparent_75%)]" />

        <div className="relative flex flex-col gap-7 p-6 sm:p-8 lg:flex-row lg:items-center lg:justify-between lg:p-10">
          <div className="max-w-2xl">
            <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-blue-400/15 bg-blue-400/[0.07] px-3 py-1.5 text-[10px] font-medium tracking-wide text-blue-200">
              <span className="size-1.5 rounded-full bg-blue-300" />
              YOUR ENGINEERING WORKSPACE
            </div>
            <h1 className="max-w-xl text-[30px] font-semibold leading-[1.15] tracking-[-0.055em] text-white sm:text-[38px]">
              Understand your codebase.
              <span className="text-slate-400"> Before it surprises you.</span>
            </h1>
            <p className="mt-4 max-w-xl text-[13px] leading-6 text-slate-400 sm:text-sm">
              Explore system structure, trace dependencies and investigate
              change impact across complex repositories — with evidence you can
              follow.
            </p>
            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Link
                href="/repositories"
                className="inline-flex h-10 items-center gap-2 rounded-lg bg-blue-500 px-4 text-xs font-semibold text-white shadow-[0_5px_20px_rgba(59,130,246,0.18)] transition hover:bg-blue-400"
              >
                <Plus size={15} />
                Connect a repository
                <ArrowRight size={14} />
              </Link>
              <span className="text-[10px] text-slate-500">
                Start with a GitHub repository
              </span>
            </div>
          </div>

          <div className="hidden w-[220px] shrink-0 lg:block">
            <div className="relative mx-auto flex size-[184px] items-center justify-center">
              <div className="absolute inset-3 rounded-full border border-blue-300/10" />
              <div className="absolute inset-7 rounded-full border border-blue-300/15" />
              <div className="absolute inset-[43px] rounded-full border border-dashed border-blue-300/20" />
              <div className="absolute size-20 rounded-2xl border border-blue-300/20 bg-blue-400/[0.08] shadow-[0_0_60px_rgba(59,130,246,0.12)]" />
              <Workflow size={34} strokeWidth={1.15} className="relative text-blue-200" />
              <span className="absolute left-5 top-10 size-2 rounded-full bg-blue-300 shadow-[0_0_12px_#60a5fa]" />
              <span className="absolute right-7 top-12 size-1.5 rounded-full bg-slate-400" />
              <span className="absolute bottom-8 left-10 size-1.5 rounded-full bg-blue-400" />
              <span className="absolute bottom-10 right-8 size-2 rounded-full bg-slate-500" />
            </div>
            <p className="text-center text-[9px] font-medium uppercase tracking-[0.2em] text-slate-600">
              From source to system insight
            </p>
          </div>
        </div>
      </section>

      {/* Metrics */}
      <section>
        <SectionHeading eyebrow="Workspace snapshot" title="Your system at a glance" />
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {metrics.map((metric) => {
            const Icon = metric.icon;
            return (
              <div
                key={metric.label}
                className="group rounded-xl border border-white/[0.07] bg-[#0e1521] p-4 transition duration-200 hover:border-white/[0.13] hover:bg-[#111a29]"
              >
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-medium text-slate-400">
                    {metric.label}
                  </span>
                  <div className="flex size-8 items-center justify-center rounded-lg border border-white/[0.07] bg-white/[0.025] text-slate-400 transition group-hover:text-blue-300">
                    <Icon size={15} strokeWidth={1.7} />
                  </div>
                </div>
                <div className="mt-5 text-[27px] font-semibold tracking-[-0.05em] text-slate-200">
                  {metric.value}
                </div>
                <p className="mt-1 text-[10px] text-slate-600">{metric.note}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Main content */}
      <div className="grid gap-6 xl:grid-cols-[1.55fr_1fr]">
        <section className="min-w-0">
          <SectionHeading
            eyebrow="Your code"
            title="Repositories"
            action={
              <Link
                href="/repositories"
                className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 transition hover:text-blue-300"
              >
                View all <ArrowUpRight size={13} />
              </Link>
            }
          />

          <div className="flex min-h-[250px] flex-col items-center justify-center rounded-xl border border-dashed border-white/[0.12] bg-[#0d1420] px-6 py-9 text-center">
            <div className="flex size-12 items-center justify-center rounded-2xl border border-white/[0.08] bg-white/[0.03] text-slate-400">
              <GitBranch size={21} strokeWidth={1.5} />
            </div>
            <h3 className="mt-4 text-sm font-semibold text-slate-200">
              No repository connected
            </h3>
            <p className="mt-2 max-w-sm text-xs leading-5 text-slate-500">
              Connect a GitHub repository to start indexing its structure and
              building a navigable map of your system.
            </p>
            <Link
              href="/repositories"
              className="mt-5 inline-flex h-9 items-center gap-2 rounded-lg border border-white/10 bg-white/[0.045] px-3.5 text-[11px] font-medium text-slate-200 transition hover:border-blue-400/30 hover:bg-blue-400/[0.07] hover:text-blue-200"
            >
              Explore repositories <ArrowRight size={13} />
            </Link>
          </div>
        </section>

        <section className="min-w-0">
          <SectionHeading eyebrow="Platform activity" title="Recent activity" />
          <div className="flex min-h-[250px] flex-col items-center justify-center rounded-xl border border-white/[0.07] bg-[#0e1521] px-6 py-8 text-center">
            <div className="flex size-11 items-center justify-center rounded-xl border border-white/[0.07] bg-white/[0.025] text-slate-500">
              <Activity size={19} strokeWidth={1.6} />
            </div>
            <h3 className="mt-4 text-xs font-semibold text-slate-300">
              Nothing to report yet
            </h3>
            <p className="mt-2 max-w-[240px] text-[11px] leading-5 text-slate-500">
              Repository ingestion and investigation events will appear here
              when you start working with a codebase.
            </p>
          </div>
        </section>
      </div>

      {/* Capabilities */}
      <section>
        <SectionHeading
          eyebrow="What you can do"
          title="Explore system intelligence"
        />
        <div className="grid gap-3 lg:grid-cols-3">
          {capabilities.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.title}
                href={item.href}
                className="group rounded-xl border border-white/[0.07] bg-[#0e1521] p-5 transition duration-200 hover:-translate-y-0.5 hover:border-blue-400/20 hover:bg-[#111a29]"
              >
                <div className="flex items-start justify-between">
                  <div className="flex size-9 items-center justify-center rounded-lg border border-blue-400/10 bg-blue-400/[0.07] text-blue-300">
                    <Icon size={17} strokeWidth={1.7} />
                  </div>
                  <ArrowUpRight
                    size={15}
                    className="text-slate-600 transition group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-blue-300"
                  />
                </div>
                <h3 className="mt-5 text-[13px] font-semibold text-slate-200">
                  {item.title}
                </h3>
                <p className="mt-2 min-h-[42px] text-[11px] leading-5 text-slate-500">
                  {item.description}
                </p>
                <div className="mt-5 border-t border-white/[0.06] pt-3 text-[9px] font-medium uppercase tracking-[0.13em] text-slate-600">
                  {item.tag}
                </div>
              </Link>
            );
          })}
        </div>
      </section>

      {/* Workflow strip */}
      <section className="rounded-xl border border-white/[0.07] bg-[#0e1521] p-5 sm:p-6">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-sm">
            <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-blue-300">
              <ShieldCheck size={13} />
              The Syntrix workflow
            </div>
            <h2 className="mt-2 text-sm font-semibold text-slate-100">
              From repository to reliable insight.
            </h2>
            <p className="mt-1.5 text-[11px] leading-5 text-slate-500">
              A structured pipeline that turns source code into evidence-backed
              system understanding.
            </p>
          </div>

          <div className="grid flex-1 gap-2 sm:grid-cols-4">
            {[
              { number: "01", label: "Connect", detail: "Source repository" },
              { number: "02", label: "Parse", detail: "Code structure" },
              { number: "03", label: "Map", detail: "System graph" },
              { number: "04", label: "Investigate", detail: "Impact & evidence" },
            ].map((step, index) => (
              <div key={step.number} className="relative rounded-lg border border-white/[0.06] bg-white/[0.02] p-3">
                <div className="text-[9px] font-semibold tracking-wider text-blue-300/70">
                  {step.number}
                </div>
                <div className="mt-2 text-[11px] font-semibold text-slate-200">
                  {step.label}
                </div>
                <div className="mt-1 text-[9px] text-slate-600">
                  {step.detail}
                </div>
                {index < 3 && (
                  <div className="absolute -right-2.5 top-1/2 z-10 hidden -translate-y-1/2 text-slate-600 sm:block">
                    <ArrowRight size={12} />
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}