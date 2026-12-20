
export type Repository = {
  id: number;
  organization_id: number;
  github_repo_id: number;
  name: string;
  full_name: string;
  html_url: string;
  clone_url: string;
  default_branch: string;
  is_private: boolean;
  created_at: string;
};

export type GitHubRepositoryOption = {
  github_repo_id: number;
  name: string;
  full_name: string;
  html_url: string;
  clone_url: string;
  default_branch: string;
  is_private: boolean;
};

export type RepositoryIngestion = {
  id: number;
  repository_id: number;
  status: string;
  branch_name: string | null;
  commit_sha: string | null;
  total_files: number;
  processed_files: number;
  failed_files: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
};
