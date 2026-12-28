
import { apiRequest } from "@/lib/api/client";

export type GraphNode = {
  id: string;
  type: string;
  label: string;
  data: Record<string, unknown>;
};

export type GraphEdge = {
  id: string;
  source: string;
  target: string;
  type: string;
  label?: string;
  data?: Record<string, unknown>;
};

export type GraphResponse = {
  repository_id: number;
  ingestion_id: number;
  nodes: GraphNode[];
  edges: GraphEdge[];
  total_nodes: number;
  returned_nodes: number;
  has_more: boolean;
  next_offset: number | null;
};

export type NeighborsResponse = {
  repository_id: number;
  ingestion_id: number;
  center_node_id: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  total_edges: number;
  returned_edges: number;
  has_more: boolean;
};

export type Repository = {
  id: number;
  organization_id: number;
  name: string;
  full_name: string;
  default_branch: string;
  html_url: string;
};

export type Ingestion = {
  id: number;
  repository_id: number;
  status: string;
  branch_name: string | null;
  commit_sha: string | null;
  total_files: number;
  processed_files: number;
  failed_files: number;
};

export type ImpactResponse = {
  target?: Record<string, unknown>;
  summary: {
    direct_callers: number;
    indirect_callers: number;
    total_unique_callers: number;
    total_call_paths: number;
    max_depth: number;
  };
  callers?: Array<Record<string, unknown>>;
  call_chains?: Array<Record<string, unknown>>;
};

export type GraphDeclarationResponse = {
  repository_id: number;
  ingestion_id: number;
  declarations: GraphNode[];
};

type GraphOptions = {
  offset?: number;
  limit?: number;
  nodeTypes?: string[];
  relationshipTypes?: string[];
};

function buildGraphQuery(options: GraphOptions = {}): string {
  const params = new URLSearchParams();

  if (options.offset !== undefined) {
    params.set("offset", String(options.offset));
  }

  if (options.limit !== undefined) {
    params.set("limit", String(options.limit));
  }

  options.nodeTypes?.forEach((type) => {
    params.append("node_types", type);
  });

  options.relationshipTypes?.forEach((type) => {
    params.append("relationship_types", type);
  });

  return params.toString();
}

export function getRepositories(organizationId: number) {
  return apiRequest<Repository[]>(
    `/organizations/${organizationId}/repositories`,
  );
}

export function getIngestions(repositoryId: number) {
  return apiRequest<Ingestion[]>(
    `/repositories/${repositoryId}/ingestions`,
  );
}

export function getDependencyGraph(
  repositoryId: number,
  ingestionId: number,
  options: GraphOptions = {},
) {
  const query = buildGraphQuery(options);

  return apiRequest<GraphResponse>(
    `/repositories/${repositoryId}/ingestions/${ingestionId}/graph${
      query ? `?${query}` : ""
    }`,
  );
}

export function getNodeNeighbors(
  repositoryId: number,
  ingestionId: number,
  nodeId: string,
  options: GraphOptions = {},
) {
  const query = buildGraphQuery(options);

  return apiRequest<NeighborsResponse>(
    `/repositories/${repositoryId}/ingestions/${ingestionId}/graph/${encodeURIComponent(
      nodeId,
    )}/neighbors${query ? `?${query}` : ""}`,
  );
}

export function getFunctionImpact(
  repositoryId: number,
  ingestionId: number,
  graphId: string,
) {
  return apiRequest<ImpactResponse>(
    `/repositories/${repositoryId}/ingestions/${ingestionId}/impact/${encodeURIComponent(
      graphId,
    )}`,
  );
}


export function getGraphDeclarations(
  repositoryId: number,
  ingestionId: number,
  filePath: string,
  symbolName: string,
) {
  const params = new URLSearchParams({
    file_path: filePath,
    symbol_name: symbolName,
  });

  return apiRequest<GraphDeclarationResponse>(
    `/repositories/${repositoryId}/ingestions/${ingestionId}/graph/declarations?${params.toString()}`,
  );
}