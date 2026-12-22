
"use client";

import { useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  ExternalLink,
  GitBranch,
  LockKeyhole,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Workflow,
  Check,
  X,
  LoaderCircle,
  AlertCircle,
} from "lucide-react";



import { IconBrandGithub } from "@tabler/icons-react";
import { toast } from "sonner";

import {
 useConnectGitHub,
  useGitHubRepositories,
  useImportRepositories,
  useRepositories,
  useStartIngestion,
  useRepositoryIngestions,
  useSyncRepositoryGraph,
} from "@/hooks/use-repositories";

import type {
  GitHubRepositoryOption,
  Repository,
  RepositoryIngestion,
} from "@/types/repository";


function ErrorMessage({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-red-400/15 bg-red-400/[0.06] p-3 text-xs text-red-300">
      <AlertCircle size={15} className="mt-0.5 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export default function RepositoriesPage() {
  const [showPicker, setShowPicker] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [search, setSearch] = useState("");

  const repositoriesQuery = useRepositories();
  const githubQuery = useGitHubRepositories(showPicker);

  const connectMutation = useConnectGitHub();
  const importMutation = useImportRepositories();
  const ingestionMutation = useStartIngestion();

  const repositories = repositoriesQuery.data ?? [];
  const githubRepositories = githubQuery.data ?? [];

  const importedGithubIds = new Set(
    repositories.map((repository) => repository.github_repo_id),
  );

  const availableRepositories = githubRepositories.filter(
    (repository) =>
      !importedGithubIds.has(repository.github_repo_id) &&
      `${repository.full_name} ${repository.name}`
        .toLowerCase()
        .includes(search.toLowerCase()),
  );

  const toggleSelection = (id: number) => {
    setSelectedIds((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id],
    );
  };

  const handleConnect = async () => {
    try {
      await connectMutation.mutateAsync();
      toast.success("GitHub installation connected");
      setShowPicker(true);
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "GitHub connection failed",
      );
    }
  };

  const handleImport = async () => {
    if (!selectedIds.length) return;

    try {
      const imported = await importMutation.mutateAsync(selectedIds);
      toast.success(`${imported.length} repository/repositories imported`);
      setSelectedIds([]);
      setShowPicker(false);
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "Repository import failed",
      );
    }
  };

  const handleIngestion = async (repository: Repository) => {
    try {
      const result = await ingestionMutation.mutateAsync({
        repositoryId: repository.id,
      });

      toast.success(`Ingestion started · ID ${result.id}`);
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "Could not start ingestion",
      );
    }
  };

  return (
    <div className="space-y-8">
      <section className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <div className="mb-3 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.17em] text-slate-500">
            <GitBranch size={13} />
            Workspace / Repositories
          </div>
          <h1 className="text-[28px] font-semibold tracking-[-0.05em] text-slate-100 sm:text-[34px]">
            Repositories
          </h1>
          <p className="mt-2 max-w-xl text-xs leading-6 text-slate-400 sm:text-sm">
            Connect your codebases, import repositories and start analyzing
            your system architecture.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setShowPicker(false);
            setSearch("");
            repositoriesQuery.refetch();
          }}
          className="inline-flex h-9 items-center gap-2 self-start rounded-lg border border-white/[0.08] bg-white/[0.025] px-3 text-[10px] text-slate-400 transition hover:bg-white/[0.06] hover:text-slate-200 sm:self-auto"
        >
          <RefreshCw size={13} />
          Refresh
        </button>
      </section>

      <section className="grid gap-3 sm:grid-cols-3">
        {[
          {
            label: "Connected repositories",
            value: repositories.length,
            icon: GitBranch,
          },
          {
            label: "Private repositories",
            value: repositories.filter((repo) => repo.is_private).length,
            icon: LockKeyhole,
          },
          {
            label: "Repository analyses",
            value: "—",
            icon: Workflow,
          },
        ].map((metric) => {
          const Icon = metric.icon;
          return (
            <div
              key={metric.label}
              className="rounded-xl border border-white/[0.07] bg-[#0e1521] p-4"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] text-slate-400">
                  {metric.label}
                </span>
                <Icon size={15} className="text-slate-500" />
              </div>
              <div className="mt-4 text-2xl font-semibold tracking-[-0.04em] text-slate-200">
                {metric.value}
              </div>
            </div>
          );
        })}
      </section>

      {/* GitHub connection / repository picker */}
      <section className="overflow-hidden rounded-xl border border-white/[0.08] bg-[#0e1521]">
        <div className="flex flex-col gap-3 border-b border-white/[0.07] p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              GitHub repositories
            </h2>
            <p className="mt-1 text-[11px] text-slate-500">
              Discover accessible repositories and import them into Syntrix.
            </p>
          </div>

          <div className="flex items-center gap-2">
            {!showPicker ? (
              <button
                type="button"
                onClick={handleConnect}
                disabled={connectMutation.isPending}
                className="inline-flex h-9 items-center gap-2 rounded-lg bg-blue-500 px-3.5 text-[10px] font-semibold text-white transition hover:bg-blue-400 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {connectMutation.isPending ? (
                  <LoaderCircle size={14} className="animate-spin" />
                ) : (
                   <IconBrandGithub size={20} stroke={1.8} />
                )}
                Connect GitHub
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setShowPicker(false)}
                className="inline-flex h-9 items-center gap-2 rounded-lg border border-white/10 px-3 text-[10px] text-slate-400 hover:bg-white/[0.05]"
              >
                <X size={13} />
                Close picker
              </button>
            )}
          </div>
        </div>

        {connectMutation.isError && (
          <div className="p-5">
            <ErrorMessage message={connectMutation.error.message} />
          </div>
        )}

        {showPicker ? (
          <div className="p-5">
            <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-xs font-semibold text-slate-200">
                  Available repositories
                </h3>
                <p className="mt-1 text-[10px] text-slate-500">
                  Select repositories to import into your workspace.
                </p>
              </div>

              <div className="flex h-9 items-center gap-2 rounded-lg border border-white/[0.08] bg-[#090e17] px-3 transition-colors focus-within:border-blue-500/40 focus-within:ring-1 focus-within:ring-blue-500/20 sm:w-[220px]">
                  <Search size={13} className="shrink-0 text-slate-600" />

                  <input
                    type="text"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Search repositories..."
                    autoComplete="off"
                    className="h-full min-w-0 flex-1 border-0 bg-transparent p-0 text-[11px] text-slate-200 outline-none ring-0 placeholder:text-slate-600 focus:border-0 focus:outline-none focus:ring-0 focus-visible:outline-none focus-visible:ring-0"
                  />
                  </div>

          
            </div>

            {githubQuery.isLoading ? (
              <div className="flex min-h-36 items-center justify-center gap-2 text-xs text-slate-500">
                <LoaderCircle size={16} className="animate-spin" />
                Loading accessible repositories...
              </div>
            ) : githubQuery.isError ? (
              <ErrorMessage message={githubQuery.error.message} />
            ) : availableRepositories.length === 0 ? (
             <div className="flex flex-col items-center justify-center py-12 text-center">
                <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full border border-emerald-500/20 bg-emerald-500/10">
                  <Check className="h-7 w-7 text-emerald-400" />
                </div>

                <h3 className="text-base font-semibold text-white">
                  All repositories are imported
                </h3>

                <p className="mt-2 max-w-md text-sm leading-6 text-slate-400">
                  You've imported all {githubRepositories.length} repositories accessible
                  through your GitHub installation. New repositories will appear here
                  when you add them to GitHub.
                </p>

                <div className="mt-5 inline-flex items-center gap-2 rounded-full border border-emerald-500/20 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-400">
                  <Check className="h-3.5 w-3.5" />
                  {githubRepositories.length} of {githubRepositories.length} imported
                </div>
              </div>
            ) : (
              <div className="max-h-[360px] space-y-1 overflow-y-auto">
                {availableRepositories.map((repository) => {
                  const selected = selectedIds.includes(
                    repository.github_repo_id,
                  );

                  return (
                    <RepositoryOption
                      key={repository.github_repo_id}
                      repository={repository}
                      selected={selected}
                      onToggle={() =>
                        toggleSelection(repository.github_repo_id)
                      }
                    />
                  );
                })}
              </div>
            )}

            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.07] pt-4">
              <span className="text-[10px] text-slate-500">
                {selectedIds.length} selected
              </span>
              <button
                type="button"
                onClick={handleImport}
                disabled={
                  selectedIds.length === 0 ||
                  importMutation.isPending ||
                  githubQuery.isLoading
                }
                className="inline-flex h-9 items-center gap-2 rounded-lg bg-blue-500 px-4 text-[10px] font-semibold text-white transition hover:bg-blue-400 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {importMutation.isPending ? (
                  <LoaderCircle size={13} className="animate-spin" />
                ) : (
                  <Plus size={13} />
                )}
                Import selected
              </button>
            </div>

            {importMutation.isError && (
              <div className="mt-4">
                <ErrorMessage message={importMutation.error.message} />
              </div>
            )}
          </div>
        ) : (
          <div className="flex min-h-[180px] flex-col items-center justify-center px-5 py-9 text-center">
            <div className="flex size-12 items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.03] text-slate-300">
              <IconBrandGithub size={20} stroke={1.8} />
            </div>
            <h3 className="mt-4 text-xs font-semibold text-slate-200">
              Discover your GitHub repositories
            </h3>
            <p className="mt-2 max-w-sm text-[10px] leading-5 text-slate-500">
              Connect the GitHub App installation associated with your
              organization to see which repositories are available for import.
            </p>
          </div>
        )}
      </section>

      {/* Imported repositories */}
      <section className="overflow-hidden rounded-xl border border-white/[0.08] bg-[#0e1521]">
        <div className="flex items-center justify-between border-b border-white/[0.07] p-5">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              Imported repositories
            </h2>
            <p className="mt-1 text-[11px] text-slate-500">
              Repositories saved in your Syntrix organization.
            </p>
          </div>
          <span className="rounded-md border border-white/[0.08] bg-white/[0.025] px-2 py-1 text-[10px] text-slate-400">
            {repositories.length} total
          </span>
        </div>

        {repositoriesQuery.isLoading ? (
          <div className="flex min-h-36 items-center justify-center gap-2 text-xs text-slate-500">
            <LoaderCircle size={15} className="animate-spin" />
            Loading repositories...
          </div>
        ) : repositoriesQuery.isError ? (
          <div className="p-5">
            <ErrorMessage message={repositoriesQuery.error.message} />
          </div>
        ) : repositories.length === 0 ? (
          <div className="flex min-h-44 flex-col items-center justify-center px-5 text-center">
            <GitBranch size={23} className="text-slate-500" />
            <p className="mt-3 text-xs font-medium text-slate-300">
              No imported repositories
            </p>
            <p className="mt-1 text-[10px] text-slate-500">
              Connect GitHub and import your first repository to get started.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-white/[0.055]">
            {repositories.map((repository) => (
              <RepositoryRow
                key={repository.id}
                repository={repository}
                isStarting={
                  ingestionMutation.isPending &&
                  ingestionMutation.variables?.repositoryId === repository.id
                }
                
                
                onStart={() => handleIngestion(repository)}
              />
            ))}
          </div>
        )}
      </section>

      <section className="flex items-start gap-3 rounded-xl border border-white/[0.07] bg-[#0e1521] p-4">
        <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg bg-emerald-400/[0.08] text-emerald-300">
          <ShieldCheck size={16} />
        </div>
        <div>
          <h3 className="text-xs font-semibold text-slate-200">
            Repository intelligence pipeline
          </h3>
          <p className="mt-1 text-[10px] leading-5 text-slate-500">
            Imported repository metadata is stored separately from ingestion.
            Starting an analysis creates an ingestion record, which can then
            be used to build the dependency graph.
          </p>
          <Link
            href="/graph"
            className="mt-2 inline-flex items-center gap-1 text-[10px] text-slate-400 transition hover:text-blue-300"
          >
            Open graph workspace <ArrowRight size={11} />
          </Link>
        </div>
      </section>
    </div>
  );
}

function RepositoryOption({
  repository,
  selected,
  onToggle,
}: {
  repository: GitHubRepositoryOption;
  selected: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      className={`flex w-full items-center gap-3 rounded-lg border p-3 text-left transition ${
        selected
          ? "border-blue-400/25 bg-blue-400/[0.07]"
          : "border-transparent hover:bg-white/[0.035]"
      }`}
    >
      <div
        className={`flex size-5 shrink-0 items-center justify-center rounded border ${
          selected
            ? "border-blue-400 bg-blue-500 text-white"
            : "border-white/20 bg-white/[0.025] text-transparent"
        }`}
      >
        <Check size={12} />
      </div>

      <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-white/[0.045] text-slate-400">
        <GitBranch size={15} />
      </div>

      <div className="min-w-0 flex-1">
        <div className="truncate text-[11px] font-medium text-slate-200">
          {repository.full_name}
        </div>
        <div className="mt-1 text-[9px] text-slate-500">
          {repository.default_branch}
        </div>
      </div>

      {repository.is_private && (
        <LockKeyhole size={13} className="shrink-0 text-slate-500" />
      )}
    </button>
  );
}

function RepositoryRow({
  repository,
  isStarting,
  onStart,
}: {
  repository: Repository;
  isStarting: boolean;
  onStart: () => void;
}) {
  const ingestionsQuery = useRepositoryIngestions(repository.id);
  const syncMutation = useSyncRepositoryGraph();

const handleGraphSync = (ingestionId: number) => {
  syncMutation.mutate(
    { repositoryId: repository.id, ingestionId },
    {
      onSuccess: () =>
        toast.success(`Graph synchronized · Ingestion #${ingestionId}`),
      onError: (error) =>
        toast.error(
          error instanceof Error
            ? error.message
            : "Graph synchronization failed",
        ),
    },
  );
};

  const ingestions = ingestionsQuery.data ?? [];
  const latestIngestion = ingestions[0];

  const getStatusStyles = (status: string) => {
    switch (status.toLowerCase()) {
      case "completed":
        return "border-emerald-500/20 bg-emerald-500/[0.08] text-emerald-400";

      case "failed":
        return "border-red-500/20 bg-red-500/[0.08] text-red-400";

      case "pending":
      case "running":
      case "processing":
      case "in_progress":
        return "border-blue-500/20 bg-blue-500/[0.08] text-blue-400";

      default:
        return "border-white/10 bg-white/[0.04] text-slate-400";
    }
  };

  const formatDate = (value: string | null | undefined) => {
    if (!value) return "—";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleString("en-IN", {
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  return (
    <div className="border-b border-white/[0.055] p-4 last:border-b-0">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.07] bg-white/[0.025] text-slate-300">
            <GitBranch size={16} />
          </div>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="truncate text-xs font-semibold text-slate-200">
                {repository.full_name}
              </span>

              {repository.is_private && (
                <LockKeyhole size={11} className="text-slate-500" />
              )}
            </div>

            <div className="mt-1 flex flex-wrap items-center gap-2 text-[9px] text-slate-500">
              <span>{repository.default_branch}</span>
              <span>·</span>
              <span>Repository ID: {repository.id}</span>
              <span>·</span>

              <a
                href={repository.html_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 hover:text-blue-300"
              >
                GitHub <ExternalLink size={9} />
              </a>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              {ingestionsQuery.isLoading ? (
                <span className="inline-flex items-center gap-1.5 text-[10px] text-slate-500">
                  <LoaderCircle size={11} className="animate-spin" />
                  Loading analysis status...
                </span>
              ) : ingestionsQuery.isError ? (
                <span className="text-[10px] text-red-400">
                  Could not load ingestion history
                </span>
              ) : latestIngestion ? (
                <>
                  <span
                    className={`rounded-md border px-2 py-1 text-[9px] font-medium uppercase tracking-wide ${getStatusStyles(
                      latestIngestion.status,
                    )}`}
                  >
                    {latestIngestion.status}
                  </span>

                  <span className="text-[10px] text-slate-500">
                    {latestIngestion.processed_files}/
                    {latestIngestion.total_files} files
                  </span>

                  <span className="text-[10px] text-slate-600">·</span>

                  <span className="text-[10px] text-slate-500">
                    Last analyzed {formatDate(latestIngestion.created_at)}
                  </span>
                </>
              ) : (
                <span className="text-[10px] text-slate-500">
                  Not analyzed yet
                </span>
              )}
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={onStart}
          disabled={isStarting}
          className="inline-flex h-8 shrink-0 items-center justify-center gap-2 self-start rounded-lg border border-blue-400/15 bg-blue-400/[0.06] px-3 text-[10px] font-medium text-blue-200 transition hover:bg-blue-400/[0.12] disabled:opacity-50 sm:self-auto"
        >
          {isStarting ? (
            <LoaderCircle size={12} className="animate-spin" />
          ) : (
            <Workflow size={12} />
          )}
          Start analysis
        </button>
      </div>

      {ingestions.length > 0 && (
        <details className="group mt-4 border-t border-white/[0.055] pt-3">
          <summary className="flex cursor-pointer list-none items-center justify-between text-[10px] text-slate-400 transition hover:text-slate-200">
            <span>
              Ingestion history ({ingestions.length})
            </span>

            <span className="transition-transform group-open:rotate-180">
              <ArrowRight size={12} className="rotate-90" />
            </span>
          </summary>

          <div className="mt-3 space-y-2">
            {ingestions.map((ingestion: RepositoryIngestion) => (
              <div
                key={ingestion.id}
                className="rounded-lg border border-white/[0.055] bg-[#090e17] p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-medium text-slate-200">
                      Ingestion #{ingestion.id}
                    </span>

                    <span
                      className={`rounded border px-1.5 py-0.5 text-[8px] uppercase tracking-wide ${getStatusStyles(
                        ingestion.status,
                      )}`}
                    >
                      {ingestion.status}
                    </span>
                  </div>

                  <span className="text-[9px] text-slate-500">
                    {formatDate(ingestion.created_at)}
                  </span>
                </div>

                          {ingestion.status === "completed" && (
            <div className="mt-3 flex justify-end">
              <button
                type="button"
                onClick={() => handleGraphSync(ingestion.id)}
                disabled={syncMutation.isPending}
                className="inline-flex h-8 items-center gap-2 rounded-lg border border-blue-400/20 bg-blue-400/[0.07] px-3 text-[10px] font-medium text-blue-300 transition hover:bg-blue-400/[0.13] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {syncMutation.isPending &&
                syncMutation.variables?.ingestionId === ingestion.id ? (
                  <LoaderCircle size={12} className="animate-spin" />
                ) : (
                  <Workflow size={12} />
                )}
                Sync graph
              </button>
            </div>
          )}

                <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div>
                    <p className="text-[9px] text-slate-600">Branch</p>
                    <p className="mt-1 text-[10px] text-slate-300">
                      {ingestion.branch_name || "—"}
                    </p>
                  </div>

                  <div>
                    <p className="text-[9px] text-slate-600">Files processed</p>
                    <p className="mt-1 text-[10px] text-slate-300">
                      {ingestion.processed_files}/{ingestion.total_files}
                    </p>
                  </div>

                  <div>
                    <p className="text-[9px] text-slate-600">Failed files</p>
                    <p className="mt-1 text-[10px] text-slate-300">
                      {ingestion.failed_files}
                    </p>
                  </div>

                  {syncMutation.isSuccess &&
                syncMutation.variables?.ingestionId === ingestion.id &&
                syncMutation.data && (
                  <div className="mt-3 rounded-lg border border-emerald-500/15 bg-emerald-500/[0.05] p-3">
                    <p className="text-[10px] font-semibold text-emerald-300">
                      Graph synchronized successfully
                    </p>

                    <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                      {[
                        ["Files", syncMutation.data.files],
                        ["Classes", syncMutation.data.classes],
                        ["Methods", syncMutation.data.methods],
                        ["Functions", syncMutation.data.functions],
                        ["Calls created", syncMutation.data.calls_created],
                        ["Imports created", syncMutation.data.imports_created],
                        ["Inheritance created", syncMutation.data.inheritances_created],
                        ["Missing call endpoints", syncMutation.data.missing_call_endpoints],
                      ].map(([label, value]) => (
                        <div key={label}>
                          <p className="text-[9px] text-slate-500">{label}</p>
                          <p className="mt-1 text-sm font-semibold text-slate-200">
                            {value}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}



                  <div>
                    <p className="text-[9px] text-slate-600">Completed</p>
                    <p className="mt-1 text-[10px] text-slate-300">
                      {formatDate(ingestion.completed_at)}
                    </p>
                  </div>
                </div>

                {ingestion.commit_sha && (
                  <div className="mt-3 border-t border-white/[0.05] pt-2">
                    <p className="text-[9px] text-slate-600">Commit</p>
                    <code className="mt-1 block break-all text-[9px] text-slate-400">
                      {ingestion.commit_sha}
                    </code>
                  </div>
                )}

                {ingestion.error_message && (
                  <div className="mt-3 rounded-md border border-red-500/15 bg-red-500/[0.05] p-2 text-[10px] leading-5 text-red-300">
                    {ingestion.error_message}
                  </div>
                )}
              </div>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}