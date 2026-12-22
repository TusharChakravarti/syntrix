
import { DependencyExplorer } from "@/components/graph/dependency-explorer";
import { Network } from "lucide-react";
export default function GraphPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="mb-2 flex items-center gap-2 text-xs font-medium uppercase tracking-[0.16em] text-blue-400">
            <Network size={14} />
            Intelligence / Dependency graph
          </div>

          <h1 className="text-2xl font-semibold tracking-tight text-slate-100">
            Dependency Explorer
          </h1>

          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">
            Explore your repository structure, trace confirmed relationships,
            and investigate the impact of individual functions.
          </p>
        </div>
      </div>

      <DependencyExplorer />
    </div>
  );
}
