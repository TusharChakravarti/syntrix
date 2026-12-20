
import Link from "next/link";
import { ArrowLeft, ArrowUpRight, Construction } from "lucide-react";

export function SectionPlaceholder({
  title,
  description,
  eyebrow,
}: {
  title: string;
  description: string;
  eyebrow: string;
}) {
  return (
    <div className="mx-auto flex min-h-[65vh] max-w-3xl flex-col justify-center">
      <div className="mb-5 flex size-11 items-center justify-center rounded-xl border border-blue-400/15 bg-blue-400/[0.07] text-blue-300">
        <Construction size={19} />
      </div>

      <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-blue-300">
        {eyebrow}
      </p>

      <h1 className="mt-3 text-3xl font-semibold tracking-[-0.045em] text-slate-100 sm:text-4xl">
        {title}
      </h1>

      <p className="mt-4 max-w-xl text-sm leading-7 text-slate-400">
        {description}
      </p>

      <div className="mt-8 flex flex-wrap items-center gap-3">
        <Link
          href="/overview"
          className="inline-flex h-10 items-center gap-2 rounded-lg border border-white/10 bg-white/[0.04] px-4 text-xs font-medium text-slate-200 transition hover:bg-white/[0.08]"
        >
          <ArrowLeft size={14} />
          Back to overview
        </Link>
        <span className="inline-flex items-center gap-1.5 text-[10px] text-slate-600">
          Part of the Syntrix preview <ArrowUpRight size={11} />
        </span>
      </div>
    </div>
  );
}