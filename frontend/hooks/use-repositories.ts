
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, getOrganizationId } from "@/lib/api/client";
import type {
  GitHubRepositoryOption,
  Repository,
  RepositoryIngestion,
} from "@/types/repository";

const organizationId = () => getOrganizationId();

export function useRepositories() {
  return useQuery({
    queryKey: ["repositories", organizationId()],
    queryFn: () =>
      apiRequest<Repository[]>(
        `/organizations/${organizationId()}/repositories`,
      ),
  });
}

export function useGitHubRepositories(enabled: boolean) {
  return useQuery({
    queryKey: ["github-repositories", organizationId()],
    queryFn: () =>
      apiRequest<GitHubRepositoryOption[]>(
        `/organizations/${organizationId()}/github/repositories`,
      ),
    enabled,
    retry: false,
  });
}

export function useConnectGitHub() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      apiRequest(
        `/organizations/${organizationId()}/github_installations`,
        { method: "POST" },
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["github-repositories", organizationId()],
      });
    },
  });
}

export function useImportRepositories() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (githubRepoIds: number[]) =>
      apiRequest<Repository[]>(
        `/organizations/${organizationId()}/repositories/import`,
        {
          method: "POST",
          body: JSON.stringify({ github_repo_ids: githubRepoIds }),
        },
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["repositories", organizationId()],
      });
      queryClient.invalidateQueries({
        queryKey: ["github-repositories", organizationId()],
      });
    },
  });
}

export function useStartIngestion() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      repositoryId,
      branch,
    }: {
      repositoryId: number;
      branch?: string;
    }) =>
      apiRequest<RepositoryIngestion>(
        `/repositories/${repositoryId}/ingestions`,
        {
          method: "POST",
          body: JSON.stringify(branch ? { branch } : {}),
        },
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["repositories", organizationId()],
      });
      queryClient.invalidateQueries({
        queryKey: ["ingestions", variables.repositoryId],
      });
    },
  });
}


export function useRepositoryIngestions(repositoryId: number) {
  return useQuery({
    queryKey: ["ingestions", repositoryId],
    queryFn: () =>
      apiRequest<RepositoryIngestion[]>(
        `/repositories/${repositoryId}/ingestions`,
      ),
    enabled: Number.isFinite(repositoryId) && repositoryId > 0,
    refetchInterval: (query) => {
      const latest = query.state.data?.[0];

      const activeStatuses = [
        "pending",
        "running",
        "processing",
        "in_progress",
      ];

      return latest && activeStatuses.includes(latest.status.toLowerCase())
        ? 2000
        : false;
    },
  });
}

export type GraphSyncResult = {
  repositories: number;
  ingestions: number;
  files: number;
  classes: number;
  functions: number;
  methods: number;
  total_calls: number;
  resolved_calls: number;
  non_resolved_calls: number;
  calls_created: number;
  missing_call_endpoints: number;
  total_imports: number;
  resolved_imports: number;
  unresolved_imports: number;
  ambiguous_imports: number;
  external_imports: number;
  imports_created: number;
  missing_import_endpoints: number;
  total_inheritance_candidates: number;
  resolved_inheritances: number;
  unresolved_inheritances: number;
  ambiguous_inheritances: number;
  inheritances_created: number;
  missing_inheritance_endpoints: number;
};

export function useSyncRepositoryGraph() {
  return useMutation({
    mutationFn: ({
      repositoryId,
      ingestionId,
    }: {
      repositoryId: number;
      ingestionId: number;
    }) =>
      apiRequest<GraphSyncResult>(
        `/repositories/${repositoryId}/ingestions/${ingestionId}/graph-sync`,
        {
          method: "POST",
        },
      ),
  });
}

