
"use client";

import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  Handle,
  MarkerType,
  Position,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";

import "@xyflow/react/dist/style.css";


import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
 Activity,
  ArrowRight,
  Box,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  Code2,
  FileCode2,
  GitBranch,
  Loader2,
  Network,
  RefreshCw,
  Search,
  X,
  ExternalLink
} from "lucide-react";
import { toast } from "sonner";

import { getOrganizationId } from "@/lib/api/client";
import {
  getRepositories,
  getIngestions,
  getDependencyGraph,
  getNodeNeighbors,
  getFunctionImpact,
  getGraphDeclarations,
  type GraphNode,
  type GraphEdge,
  type Repository,
  type Ingestion,

} from "@/lib/api/graph";

type ExplorerNodeData = {
  label: string;
  nodeType: string;
  original: GraphNode;
};

type ExplorerNode = Node<ExplorerNodeData, "syntrixNode">;


const NODE_COLORS: Record<string, string> = {
  file: "#64748b",
  class: "#a78bfa",
  function: "#60a5fa",
  method: "#60a5fa",
};

const RELATIONSHIP_COLORS: Record<string, string> = {
  CALLS: "#60a5fa",
  IMPORTS: "#34d399",
  INHERITS: "#c084fc",
  HAS_METHOD: "#f59e0b",
  CONTAINS_CLASS: "#94a3b8",
};

const RELATIONSHIP_TYPES = [
  "CALLS",
  "IMPORTS",
  "INHERITS",
  "HAS_METHOD",
  "CONTAINS_CLASS",
] as const;

function getNodeSubtitle(node: GraphNode) {
  const data = node.data;

  if (typeof data.qualified_name === "string") {
    return data.qualified_name;
  }

  if (typeof data.file_path === "string") {
    return data.file_path;
  }

  if (typeof data.owner_class === "string") {
    return data.owner_class;
  }

  return node.type;
}

function makeFlowNode(
  node: GraphNode,
  index: number,
  position?: { x: number; y: number },
): ExplorerNode {
  return {
    id: node.id,
    type: "syntrixNode",
    position: position ?? {
      x: (index % 4) * 270,
      y: Math.floor(index / 4) * 150,
    },
    data: {
      label: node.label,
      nodeType: node.type,
      original: node,
    },
  };
}

/**
 * Arrange nodes into three visual lanes:
 * Files -> Classes -> Functions.
 *
 * Each lane uses a compact grid to avoid one long,
 * unstructured column of nodes.
 */
function layoutGraphNodes(graphNodes: GraphNode[]): ExplorerNode[] {
  const lanes: Record<string, GraphNode[]> = {
    file: [],
    class: [],
    function: [],
    method: [],
  };

  for (const node of graphNodes) {
    const type = lanes[node.type] ? node.type : "function";
    lanes[type].push(node);
  }

  const orderedNodes = [
    ...lanes.file.sort((a, b) => a.label.localeCompare(b.label)),
    ...lanes.class.sort((a, b) => a.label.localeCompare(b.label)),
    ...lanes.function.sort((a, b) => a.label.localeCompare(b.label)),
    ...lanes.method.sort((a, b) => a.label.localeCompare(b.label)),
  ];

  const counters: Record<string, number> = {
    file: 0,
    class: 0,
    function: 0,
    method: 0,
  };

  const laneSettings: Record<
    string,
    { x: number; columns: number }
  > = {
    file: { x: 0, columns: 4 },
    class: { x: 1250, columns: 4 },
    function: { x: 2500, columns: 4 },
    method: { x: 2500, columns: 4 },
  };

  return orderedNodes.map((node) => {
    const lane = laneSettings[node.type] ?? laneSettings.function;
    const index = counters[node.type]++;

    return makeFlowNode(node, index, {
      x: lane.x + (index % lane.columns) * 270,
      y: Math.floor(index / lane.columns) * 150,
    });
  });
}

function RelationshipProperty({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: unknown;
  mono?: boolean;
}) {
  if (
    value === null ||
    value === undefined ||
    value === ""
  ) {
    return null;
  }

  const displayValue = Array.isArray(value)
    ? value.join(", ")
    : typeof value === "boolean"
      ? value
        ? "Yes"
        : "No"
      : String(value);

  return (
    <div className="min-w-0">
      <div className="text-[10px] uppercase tracking-wider text-slate-500">
        {label.replaceAll("_", " ")}
      </div>

      <div
        className={`mt-1 break-all text-xs leading-5 text-slate-300 ${
          mono ? "font-mono" : ""
        }`}
      >
        {displayValue}
      </div>
    </div>
  );
}

function RelationshipSection({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="border-t border-[#253247] pt-4">
      <div className="mb-3 text-xs font-semibold text-slate-300">
        {title}
      </div>

      <div className="space-y-3">
        {children}
      </div>
    </div>
  );
}

function RelationshipStatus({
  status,
}: {
  status: unknown;
}) {
  const resolved = status === "resolved";

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-1 text-[10px] font-medium ${
        resolved
          ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-400"
          : "border-amber-500/20 bg-amber-500/10 text-amber-400"
      }`}
    >
      {status ? String(status) : "Structural"}
    </span>
  );
}

function makeFlowEdge(edge: GraphEdge): Edge {
  const color =
    RELATIONSHIP_COLORS[edge.type] ?? "#64748b";

  return {
    id: edge.id,
    source: edge.source,
    target: edge.target,

    // Explicitly show the direction: source -> target
    markerEnd: {
      type: MarkerType.ArrowClosed,
      width: 18,
      height: 18,
      color,
    },

    type: "smoothstep",

    data: {
  relationshipType: edge.type,
  original: edge,
},
interactionWidth: 24,

    style: {
      stroke: color,
      strokeWidth: edge.type === "CALLS" ? 1.8 : 1.6,
      opacity: 0.9,
      strokeDasharray:
        edge.type === "IMPORTS" ? "5 4" : undefined,
    },
  };
}



function SyntrixNodeView({ data, selected }: NodeProps<ExplorerNode>) {
  const color = NODE_COLORS[data.nodeType] ?? "#64748b";

  const Icon =
    data.nodeType === "file"
      ? FileCode2
      : data.nodeType === "class"
        ? Box
        : Code2;

  return (
    <div
      className="min-w-[190px] max-w-[245px] rounded-xl border bg-[#101827] shadow-xl transition-all"
      style={{
        borderColor: selected ? color : "#263449",
        boxShadow: selected ? `0 0 0 1px ${color}55` : undefined,
      }}
    >
      <Handle
        type="target"
        position={Position.Top}
        className="!h-2 !w-2 !border-0 !bg-slate-500"
      />

      <div className="flex items-center gap-3 px-3 py-3">
        <div
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg"
          style={{ backgroundColor: `${color}20`, color }}
        >
          <Icon size={17} />
        </div>

        <div className="min-w-0">
          <div className="truncate text-sm font-semibold text-slate-100">
            {data.label}
          </div>
          <div className="truncate text-[10px] uppercase tracking-wider text-slate-500">
            {data.nodeType}
          </div>
        </div>
      </div>

      <Handle
        type="source"
        position={Position.Bottom}
        className="!h-2 !w-2 !border-0 !bg-slate-500"
      />
    </div>
  );
}

const nodeTypes = {
  syntrixNode: SyntrixNodeView,
};

function Metric({
  label,
  value,
}: {
  label: string;
  value: number;
}) {
  return (
    <div className="rounded-lg border border-[#253247] bg-[#111b2a] p-3">
      <div className="text-xl font-semibold text-slate-100">{value}</div>
      <div className="mt-1 text-[11px] text-slate-500">{label}</div>
    </div>
  );
}

function ImpactDetails({
  repositoryId,
  ingestionId,
  graphId,
}: {
  repositoryId: number;
  ingestionId: number;
  graphId: string;
}) {
  const impactQuery = useQuery({
    queryKey: ["function-impact", repositoryId, ingestionId, graphId],
    queryFn: () =>
      getFunctionImpact(repositoryId, ingestionId, graphId),
    enabled: Boolean(graphId),
  });

  if (impactQuery.isPending) {
    return (
      <div className="flex items-center gap-2 py-4 text-xs text-slate-500">
        <Loader2 size={14} className="animate-spin" />
        Calculating impact...
      </div>
    );
  }

  if (impactQuery.isError) {
    return (
      <div className="py-3 text-xs text-rose-400">
        Unable to load impact analysis: {impactQuery.error.message}
      </div>
    );
  }

  const summary = impactQuery.data.summary;

  return (
    <div className="mt-4">
      <div className="mb-3 flex items-center gap-2 text-xs font-semibold text-slate-300">
        <Activity size={14} className="text-blue-400" />
        Impact analysis
      </div>

      <div className="grid grid-cols-2 gap-2">
        <Metric label="Direct callers" value={summary.direct_callers} />
        <Metric label="Indirect callers" value={summary.indirect_callers} />
        <Metric label="Unique callers" value={summary.total_unique_callers} />
        <Metric label="Call paths" value={summary.total_call_paths} />
      </div>

      <div className="mt-3 rounded-lg border border-[#253247] bg-[#111b2a] px-3 py-2">
        <div className="text-xs text-slate-500">Maximum call depth</div>
        <div className="mt-1 text-sm font-semibold text-slate-200">
          {summary.max_depth}
        </div>
      </div>
    </div>
  );
}


function NodeInspector({
  node,
  repositoryId,
  ingestionId,
  repositoryUrl,
  commitSha,
}: {
  node: ExplorerNode | undefined;
  repositoryId: number;
  ingestionId: number;
  repositoryUrl?: string;
  commitSha?: string | null;
}) {

  if (!node) {
    return (
      <div className="flex h-full flex-col items-center justify-center px-5 text-center">
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-[#172337] text-slate-500">
          <Network size={21} />
        </div>
        <div className="text-sm font-medium text-slate-300">
          Select a graph node
        </div>
        <p className="mt-2 max-w-[210px] text-xs leading-5 text-slate-500">
          Select a file, class, or function to inspect its metadata and explore
          connected dependencies.
        </p>
      </div>
    );
  }

  const original = node.data.original;
  const data = original.data;
  const filePath =
  typeof data.file_path === "string"
    ? data.file_path
    : undefined;

const githubUrl = buildGitHubSourceUrl(
  repositoryUrl,
  commitSha,
  filePath
);
  const isFunction =
    original.type === "function" || original.type === "method";

  const graphId =
    typeof data.graph_id === "string" ? data.graph_id : original.id;

  const excludedKeys = new Set([
    "decorators_json",
    "parameters_json",
    "metadata_json",
  ]);

  const details = Object.entries(data).filter(
    ([key, value]) =>
      !excludedKeys.has(key) &&
      value !== null &&
      value !== undefined &&
      typeof value !== "object",
  );

  return (
    <div className="h-full overflow-y-auto p-4">
      <div className="mb-4 flex items-center gap-2">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-500/10 text-blue-400">
          {original.type === "file" ? (
            <FileCode2 size={17} />
          ) : original.type === "class" ? (
            <Box size={17} />
          ) : (
            <Code2 size={17} />
          )}
        </div>
        {filePath && (
        <div className="mb-4 rounded-lg border border-[#253247] bg-[#111b2a] p-3">
          <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Source file
          </div>

          <div className="mb-3 break-all font-mono text-[11px] text-slate-300">
            {filePath}
          </div>

    {githubUrl ? (
      <a
        href={githubUrl}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center gap-2 rounded-md border border-blue-500/30 bg-blue-500/10 px-3 py-2 text-xs font-medium text-blue-300 transition hover:bg-blue-500/20"
      >
        Open file on GitHub
        <ExternalLink size={12} />
      </a>
    ) : (
      <div className="text-[10px] text-slate-500">
        GitHub link unavailable. Check repository and commit metadata.
      </div>
    )}
  </div>
)}

        <div className="min-w-0">
          <div className="truncate text-sm font-semibold text-slate-100">
            {original.label}
          </div>
          <div className="text-[10px] uppercase tracking-wider text-slate-500">
            {original.type}
          </div>
        </div>
      </div>

      {isFunction && (
        <ImpactDetails
          repositoryId={repositoryId}
          ingestionId={ingestionId}
          graphId={graphId}
        />
      )}

      <div className="mt-5 border-t border-[#253247] pt-4">
        <div className="mb-3 text-xs font-semibold text-slate-300">
          Node properties
        </div>

        <div className="space-y-3">
          {details.map(([key, value]) => (
            <div key={key}>
              <div className="text-[10px] uppercase tracking-wider text-slate-500">
                {key.replaceAll("_", " ")}
              </div>
              <div className="mt-1 break-all text-xs leading-5 text-slate-300">
                {String(value)}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}


function buildGitHubSourceUrl(
  repositoryUrl: string | undefined,
  commitSha: string | null | undefined,
  filePath: string | undefined,
  line?: number
): string | null {
  if (!repositoryUrl || !commitSha || !filePath) {
    return null;
  }

  const baseUrl = repositoryUrl.replace(/\/+$/, "");

  const encodedPath = filePath
    .split("/")
    .map(encodeURIComponent)
    .join("/");

  const lineAnchor =
    typeof line === "number" && Number.isFinite(line) && line > 0
      ? `#L${line}`
      : "";

  return `${baseUrl}/blob/${encodeURIComponent(commitSha)}/${encodedPath}${lineAnchor}`;
}

function RelationshipInspector({
  edge,
  graphNodes,
  repositoryUrl,
  commitSha,
  repositoryId,
  ingestionId,
}: {
  edge: GraphEdge;
  graphNodes: GraphNode[];
  repositoryUrl?: string;
  commitSha?: string | null;
  repositoryId: number | null;
  ingestionId: number | null;
}) {
  const sourceNode = graphNodes.find(
    (node) => node.id === edge.source,
  );

  const targetNode = graphNodes.find(
    (node) => node.id === edge.target,
  );

  const relationshipColor =
    RELATIONSHIP_COLORS[edge.type] ?? "#64748b";

  const metadata = edge.data ?? {};

  const getValue = (key: string): unknown => metadata[key];


  const getNodeFilePath = (node: GraphNode | undefined): string | undefined => {
    if (!node) return undefined;

    const data = node.data as Record<string, unknown>;

    const candidates = [
      data.file_path,
      data.path,
      data.source_file,
      data.filePath,
    ];

    return candidates.find(
      (value): value is string =>
        typeof value === "string" && value.trim().length > 0
    );
  };

  const sourceFile =
    (typeof getValue("source_file") === "string"
      ? (getValue("source_file") as string)
      : undefined) ?? getNodeFilePath(sourceNode);

  const targetFile =
    (typeof getValue("target_file") === "string"
      ? (getValue("target_file") as string)
      : undefined) ?? getNodeFilePath(targetNode);
    const rawSourceLine =
  edge.type === "CALLS"
    ? getValue("line")
    : edge.type === "IMPORTS" || edge.type === "INHERITS"
      ? getValue("start_line")
      : undefined;

const sourceNodeStartLine =
  typeof sourceNode?.data?.start_line === "number"
    ? sourceNode.data.start_line
    : undefined;

const sourceLine =
  typeof rawSourceLine === "number"
    ? rawSourceLine
    : typeof rawSourceLine === "string" && rawSourceLine.trim()
      ? Number(rawSourceLine)
      : sourceNodeStartLine;
  


      const importedName =
  typeof getValue("imported_name") === "string"
    ? (getValue("imported_name") as string)
    : undefined;

    const declarationQuery = useQuery({
  queryKey: [
    "graph-declarations",
    repositoryId,
    ingestionId,
    targetFile,
    importedName,
  ],
  queryFn: () =>
    getGraphDeclarations(
      repositoryId!,
      ingestionId!,
      targetFile!,
      importedName!,
    ),
  enabled:
    edge.type === "IMPORTS" &&
    repositoryId !== null &&
    ingestionId !== null &&
    Boolean(targetFile) &&
    Boolean(importedName),
  staleTime: 5 * 60 * 1000,
});

const resolvedImportedDeclaration =
  declarationQuery.data?.declarations.find(
    (declaration) =>
      (declaration.type === "class" ||
        declaration.type === "function") &&
      declaration.data.name === importedName &&
      declaration.data.file_path === targetFile,
  );

const importedDeclarationNode =
  edge.type === "IMPORTS" && importedName
    ? graphNodes.find(
        (node) =>
          (node.type === "class" || node.type === "function") &&
          node.data.file_path === targetFile &&
          node.data.name === importedName,
      )
    : undefined;
  
    const targetStartLine =
  typeof targetNode?.data?.start_line === "number"
    ? targetNode.data.start_line
    : typeof resolvedImportedDeclaration?.data.start_line === "number"
      ? resolvedImportedDeclaration.data.start_line
      : typeof importedDeclarationNode?.data?.start_line === "number"
        ? importedDeclarationNode.data.start_line
        : undefined;



      const sourceUrl = buildGitHubSourceUrl(
        repositoryUrl,
        commitSha,
        sourceFile,
        sourceLine
      );

      const targetUrl = buildGitHubSourceUrl(
        repositoryUrl,
        commitSha,
        targetFile,
        targetStartLine
      );



  const hasValue = (key: string): boolean => {
    const value = getValue(key);

    return (
      value !== null &&
      value !== undefined &&
      value !== ""
    );
  };

  const isDependency = [
    "CALLS",
    "IMPORTS",
    "INHERITS",
  ].includes(edge.type);

  return (
    <div className="h-full overflow-y-auto p-4">
      {/* Header */}
      <div className="mb-4 flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <div
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg"
            style={{
              backgroundColor: `${relationshipColor}20`,
              color: relationshipColor,
            }}
          >
            <GitBranch size={17} />
          </div>

          <div className="min-w-0">
            <div className="truncate text-sm font-semibold text-slate-100">
              {edge.type.replaceAll("_", " ")}
            </div>

            <div className="text-[10px] uppercase tracking-wider text-slate-500">
              Directed relationship
            </div>
          </div>
        </div>

        <RelationshipStatus status={getValue("status")} />
      </div>

      {/* Relationship direction */}
      <div className="mb-4 rounded-lg border border-[#253247] bg-[#111b2a] p-3">
        <div className="mb-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
          Relationship direction
        </div>

        <div className="space-y-2">
          <div>
            <div className="text-[10px] text-slate-500">
              SOURCE · FROM
            </div>

            <div className="mt-1 break-all text-sm font-medium text-slate-100">
              {sourceNode?.label ?? edge.source}
            </div>

            <div className="mt-1 text-[10px] text-slate-500">
              {sourceNode?.type ?? "Unknown node"}
            </div>
          </div>

          <div className="flex items-center gap-2 py-1">
            <div
              className="h-px flex-1"
              style={{
                backgroundColor: relationshipColor,
              }}
            />

            <ArrowRight
              size={18}
              style={{ color: relationshipColor }}
            />
          </div>

          <div>
            <div className="text-[10px] text-slate-500">
              TARGET · TO
            </div>

            <div className="mt-1 break-all text-sm font-medium text-slate-100">
              {targetNode?.label ?? edge.target}
            </div>

            <div className="mt-1 text-[10px] text-slate-500">
              {targetNode?.type ?? "Unknown node"}
            </div>
          </div>
        </div>
      </div>
      {/* GitHub source navigation */}
<div className="mb-4 rounded-lg border border-[#253247] bg-[#111b2a] p-3">
  <div className="mb-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
    Source navigation
  </div>

  <div className="space-y-3">
    <div>
      <div className="mb-1 text-[10px] text-slate-500">
        SOURCE FILE
      </div>

      <div className="mb-2 break-all font-mono text-[11px] text-slate-300">
        {sourceFile ?? "Source file unavailable"}
      </div>

      {sourceUrl ? (
        <a
          href={sourceUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-2 rounded-md border border-blue-500/30 bg-blue-500/10 px-3 py-2 text-xs font-medium text-blue-300 transition hover:bg-blue-500/20"
        >
          Open source on GitHub
          {sourceLine && Number.isFinite(sourceLine) && sourceLine > 0
            ? ` · Line ${sourceLine}`
            : ""}
          <ExternalLink size={12} />
        </a>
      ) : (
        <div className="text-[10px] text-slate-500">
          Source link unavailable. Check repository, commit, and file metadata.
        </div>
      )}
    </div>

 <div className="border-t border-[#253247] pt-3">
  <div className="mb-1 text-[10px] text-slate-500">
    TARGET FILE
  </div>

  <div className="mb-2 break-all font-mono text-[11px] text-slate-300">
    {targetFile ?? "Target file unavailable"}
  </div>

  {/* Declaration lookup status */}
  {edge.type === "IMPORTS" && declarationQuery.isFetching && (
    <div className="mb-2 text-[10px] text-blue-400">
      Resolving imported declaration...
    </div>
  )}

  {edge.type === "IMPORTS" && declarationQuery.isError && (
    <div className="mb-2 text-[10px] text-amber-400">
      Declaration metadata could not be resolved.
    </div>
  )}

  {targetUrl ? (
    <a
      href={targetUrl}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-2 rounded-md border border-[#2a3a50] px-3 py-2 text-xs font-medium text-slate-300 transition hover:bg-[#1a2638]"
    >
      Open target on GitHub
      {targetStartLine ? ` · Line ${targetStartLine}` : ""}
      <ExternalLink size={12} />
    </a>
  ) : (
    <div className="text-[10px] text-slate-500">
      Target link unavailable. Check repository, commit, and file metadata.
    </div>
  )}
</div>
  </div>
</div>

      {/* CALLS */}
      {edge.type === "CALLS" && (
        <div className="space-y-4">
          <RelationshipSection title="Call-site details">
            {hasValue("expression") && (
              <div className="rounded-lg border border-blue-500/20 bg-blue-500/5 p-3">
                <div className="text-[10px] uppercase tracking-wider text-blue-400">
                  Call expression
                </div>

                <div className="mt-2 break-all font-mono text-xs leading-5 text-blue-200">
                  {String(getValue("expression"))}
                </div>
              </div>
            )}

            <RelationshipProperty
              label="Calling function"
              value={getValue("caller_name")}
            />

            <RelationshipProperty
              label="Target function"
              value={getValue("function_name")}
            />

            <RelationshipProperty
              label="Receiver"
              value={getValue("object_name")}
            />

            <RelationshipProperty
              label="Call type"
              value={getValue("call_type")}
            />

            <RelationshipProperty
              label="Target node type"
              value={getValue("target_node_label")}
            />

            <RelationshipProperty
              label="Resolution status"
              value={getValue("status")}
            />
          </RelationshipSection>

          <RelationshipSection title="Source location">
            <RelationshipProperty
              label="Source file"
              value={getValue("source_file")}
              mono
            />

            <RelationshipProperty
              label="Target file"
              value={getValue("target_file")}
              mono
            />

            <RelationshipProperty
              label="Line number"
              value={getValue("line")}
            />

            <RelationshipProperty
              label="Start byte"
              value={getValue("start_byte")}
            />

            <RelationshipProperty
              label="End byte"
              value={getValue("end_byte")}
            />
          </RelationshipSection>
        </div>
      )}

      {/* IMPORTS */}
      {edge.type === "IMPORTS" && (
        <div className="space-y-4">
          <RelationshipSection title="Import details">
            <RelationshipProperty
              label="Module specifier"
              value={getValue("module_specifier")}
              mono
            />

            <RelationshipProperty
              label="Imported name"
              value={getValue("imported_name")}
            />

            <RelationshipProperty
              label="Local name"
              value={getValue("local_name")}
            />

            <RelationshipProperty
              label="Imported symbols"
              value={getValue("imported_names")}
            />

            <RelationshipProperty
              label="Language"
              value={getValue("language")}
            />

            <RelationshipProperty
              label="Import status"
              value={getValue("status")}
            />
          </RelationshipSection>

          <RelationshipSection title="Import location">
            <RelationshipProperty
              label="Source file"
              value={getValue("source_file")}
              mono
            />

            <RelationshipProperty
              label="Target file"
              value={getValue("target_file")}
              mono
            />

            <RelationshipProperty
              label="Start line"
              value={getValue("start_line")}
            />

            <RelationshipProperty
              label="End line"
              value={getValue("end_line")}
            />

            <RelationshipProperty
              label="Relative import"
              value={getValue("is_relative")}
            />

            <RelationshipProperty
              label="Type-only import"
              value={getValue("is_type_only")}
            />
          </RelationshipSection>
        </div>
      )}

      {/* INHERITS */}
      {edge.type === "INHERITS" && (
        <div className="space-y-4">
          <RelationshipSection title="Inheritance details">
            <RelationshipProperty
              label="Base class"
              value={getValue("base_name")}
            />

            <RelationshipProperty
              label="Inheritance status"
              value={getValue("status")}
            />
          </RelationshipSection>

          <RelationshipSection title="Source location">
            <RelationshipProperty
              label="Source file"
              value={getValue("source_file")}
              mono
            />

            <RelationshipProperty
              label="Target file"
              value={getValue("target_file")}
              mono
            />

            <RelationshipProperty
              label="Declaration line"
              value={getValue("start_line")}
            />
          </RelationshipSection>
        </div>
      )}

      {/* STRUCTURAL RELATIONSHIPS */}
      {!isDependency && (
        <RelationshipSection title="Structural relationship">
          <div className="rounded-lg border border-[#253247] bg-[#111b2a] p-3">
            <div className="text-xs leading-5 text-slate-400">
              {edge.type === "HAS_METHOD"
                ? "This relationship connects a class to one of its declared methods."
                : edge.type === "CONTAINS_CLASS"
                  ? "This relationship connects a source file to a class declared within it."
                  : "This is a structural relationship in the codebase graph."}
            </div>
          </div>
        </RelationshipSection>
      )}

      {/* Common relationship information */}
      <RelationshipSection title="Relationship identity">
        <RelationshipProperty
          label="Relationship type"
          value={edge.type}
        />

        <RelationshipProperty
          label="Relationship ID"
          value={edge.id}
          mono
        />

        {hasValue("repository_id") && (
          <RelationshipProperty
            label="Repository ID"
            value={getValue("repository_id")}
          />
        )}

        {hasValue("ingestion_id") && (
          <RelationshipProperty
            label="Ingestion ID"
            value={getValue("ingestion_id")}
          />
        )}

        {hasValue("call_site_id") && (
          <RelationshipProperty
            label="Call-site ID"
            value={getValue("call_site_id")}
            mono
          />
        )}

        {hasValue("import_id") && (
          <RelationshipProperty
            label="Import ID"
            value={getValue("import_id")}
            mono
          />
        )}

        {hasValue("inheritance_id") && (
          <RelationshipProperty
            label="Inheritance ID"
            value={getValue("inheritance_id")}
            mono
          />
        )}
      </RelationshipSection>
    </div>
  );
}




function DependencyExplorerContent() {
  const queryClient = useQueryClient();
  const { fitView } = useReactFlow();

    const [activeRelationships, setActiveRelationships] = useState<
    Set<string>
    >(() => new Set(RELATIONSHIP_TYPES));

    const [organizationId] = useState(() => {
        try {
        return getOrganizationId();
        } catch {
        return 0;
        }
    });


  const [repositoryId, setRepositoryId] = useState<number | null>(null);
  const [ingestionId, setIngestionId] = useState<number | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [expanding, setExpanding] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [totalNodes, setTotalNodes] = useState(0);


  const [nodes, setNodes, onNodesChange] = useNodesState<ExplorerNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);

  const [revealedNodeIds, setRevealedNodeIds] = useState<Set<string>>(
  () => new Set(),
);
const [selectedRelationship, setSelectedRelationship] =
  useState<GraphEdge | null>(null);

  const repositoriesQuery = useQuery({
    queryKey: ["repositories", organizationId],
    queryFn: () => getRepositories(organizationId),
    enabled: organizationId > 0,
  });

  const repositories = repositoriesQuery.data ?? [];

  const ingestionsQuery = useQuery({
    queryKey: ["ingestions", repositoryId],
    queryFn: () => getIngestions(repositoryId!),
    enabled: repositoryId !== null,
  });

  const ingestions = ingestionsQuery.data ?? [];
  const selectedRepository = repositories.find(
  (item) => item.id === repositoryId
);

const selectedIngestion = ingestions.find(
  (item) => item.id === ingestionId
);
  const graphQuery = useQuery({
    queryKey: ["dependency-graph", repositoryId, ingestionId],
    queryFn: () =>
      getDependencyGraph(repositoryId!, ingestionId!, {
        offset: 0,
        limit: 80,
      }),
    enabled: repositoryId !== null && ingestionId !== null,
  });

  useEffect(() => {
    if (repositories.length > 0 && repositoryId === null) {
      setRepositoryId(repositories[0].id);
    }
  }, [repositories, repositoryId]);

  useEffect(() => {
    if (ingestions.length > 0) {
      const completed =
        ingestions.find((item) => item.status === "completed") ??
        ingestions[0];

      setIngestionId(completed.id);
    } else if (repositoryId !== null && !ingestionsQuery.isPending) {
      setIngestionId(null);
    }
  }, [ingestions, repositoryId, ingestionsQuery.isPending]);

  useEffect(() => {
    if (!graphQuery.data) return;

    const response = graphQuery.data;

    setNodes(layoutGraphNodes(response.nodes));
    setEdges(response.edges.map(makeFlowEdge));

    setTotalNodes(response.total_nodes);
    setHasMore(response.has_more);
    setNextOffset(response.next_offset);
    setSelectedNodeId(null);
  }, [graphQuery.data, setNodes, setEdges]);

  const selectedNode = useMemo(
    () => nodes.find((node) => node.id === selectedNodeId),
    [nodes, selectedNodeId],
  );

const visibleNodes = useMemo(() => {
  const value = search.trim().toLowerCase();

  if (!value) return nodes;

  return nodes.filter((node) => {
    const matchesSearch =
      node.data.label.toLowerCase().includes(value) ||
      node.data.nodeType.toLowerCase().includes(value) ||
      getNodeSubtitle(node.data.original)
        .toLowerCase()
        .includes(value);

    return matchesSearch || revealedNodeIds.has(node.id);
  });
}, [nodes, search, revealedNodeIds]);





const visibleEdges = useMemo(() => {
  const visibleIds = new Set(visibleNodes.map((node) => node.id));

  return edges.filter((edge) => {
    const relationshipType = String(
      edge.data?.relationshipType ?? "",
    );

    return (
      visibleIds.has(edge.source) &&
      visibleIds.has(edge.target) &&
      activeRelationships.has(relationshipType)
    );
  });
}, [edges, visibleNodes, activeRelationships]);



  const expandSelectedNode = useCallback(async () => {
    if (!selectedNode || repositoryId === null || ingestionId === null) {
      return;
    }

    setExpanding(true);

    try {
      const response = await queryClient.fetchQuery({
        queryKey: [
          "node-neighbors",
          repositoryId,
          ingestionId,
          selectedNode.id,
        ],
        queryFn: () =>
          getNodeNeighbors(
            repositoryId,
            ingestionId,
            selectedNode.id,
            { limit: 60 },
          ),
        staleTime: 30_000,
      });
      setRevealedNodeIds((current) => {
        const next = new Set(current);

        next.add(selectedNode.id);

        response.nodes.forEach((node) => {
            next.add(node.id);
        });

        return next;
        });

      const center = selectedNode.position;

      setNodes((current) => {
        const existing = new Set(current.map((node) => node.id));

        const additions = response.nodes
          .filter((node) => !existing.has(node.id))
          .map((node, index) => {
            const angle =
              (index / Math.max(response.nodes.length, 1)) * Math.PI * 2;

            return makeFlowNode(node, index, {
              x: center.x + Math.cos(angle) * 330,
              y: center.y + Math.sin(angle) * 230,
            });
          });

        return [...current, ...additions];
      });

      setEdges((current) => {
        const existing = new Set(current.map((edge) => edge.id));
        const additions = response.edges
          .filter((edge) => !existing.has(edge.id))
          .map(makeFlowEdge);

        return [...current, ...additions];
      });

      if (response.has_more) {
        toast.info(
          `Showing ${response.returned_edges} of ${response.total_edges} connected relationships.`,
        );
      } else {
        toast.success(
          `Expanded ${response.nodes.length} connected nodes.`,
        );
      }
    } catch (error) {
      toast.error(
        error instanceof Error
          ? error.message
          : "Could not expand this node.",
      );
    } finally {
      setExpanding(false);
    }
  }, [
    selectedNode,
    repositoryId,
    ingestionId,
    queryClient,
    setNodes,
    setEdges,
  ]);

  const loadMore = useCallback(async () => {
    if (
      repositoryId === null ||
      ingestionId === null ||
      nextOffset === null
    ) {
      return;
    }

    setLoadingMore(true);

    try {
      const response = await getDependencyGraph(
        repositoryId,
        ingestionId,
        {
          offset: nextOffset,
          limit: 80,
        },
      );

      setNodes((current) => {
        const existing = new Set(current.map((node) => node.id));
        const additions = response.nodes.filter(
  (node) => !existing.has(node.id),
);

const combined = [
  ...current.map((node) => node.data.original),
  ...additions,
];

return layoutGraphNodes(combined);
       
      });

      setEdges((current) => {
        const existing = new Set(current.map((edge) => edge.id));
        const additions = response.edges
          .filter((edge) => !existing.has(edge.id))
          .map(makeFlowEdge);

        return [...current, ...additions];
      });

      setHasMore(response.has_more);
      setNextOffset(response.next_offset);
      toast.success(`Loaded ${response.returned_nodes} more nodes.`);
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "Could not load more nodes.",
      );
    } finally {
      setLoadingMore(false);
    }
  }, [repositoryId, ingestionId, nextOffset, setNodes, setEdges]);

  const refreshGraph = useCallback(async () => {
    if (repositoryId === null || ingestionId === null) return;

    await queryClient.invalidateQueries({
      queryKey: ["dependency-graph", repositoryId, ingestionId],
    });
  }, [queryClient, repositoryId, ingestionId]);

  const handleRepositoryChange = (value: string) => {
    setRepositoryId(Number(value));
    setIngestionId(null);
    setSelectedNodeId(null);
    setNodes([]);
    setEdges([]);
  };

  const handleIngestionChange = (value: string) => {
    setIngestionId(Number(value));
    setSelectedNodeId(null);
    setNodes([]);
    setEdges([]);
  };

  if (organizationId <= 0) {
    return (
      <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-5 text-sm text-amber-300">
        Set a valid NEXT_PUBLIC_ORGANIZATION_ID in frontend/.env.local.
      </div>
    );
  }

  if (repositoriesQuery.isPending) {
    return (
      <div className="flex min-h-[420px] items-center justify-center gap-2 text-sm text-slate-400">
        <Loader2 size={17} className="animate-spin" />
        Loading repositories...
      </div>
    );
  }

  if (repositoriesQuery.isError) {
    return (
      <div className="rounded-xl border border-rose-500/20 bg-rose-500/5 p-5 text-sm text-rose-300">
        Failed to load repositories: {repositoriesQuery.error.message}
      </div>
    );
  }

  if (repositories.length === 0) {
    return (
      <div className="rounded-xl border border-[#253247] bg-[#101827] p-8 text-center">
        <GitBranch className="mx-auto mb-3 text-slate-500" size={25} />
        <div className="text-sm font-medium text-slate-200">
          No repositories found
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Import a GitHub repository before exploring its dependency graph.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#253247] bg-[#101827] p-3">
        <div className="flex min-w-[220px] flex-1 flex-col gap-1">
          <label className="text-[10px] uppercase tracking-wider text-slate-500">
            Repository
          </label>
          <div className="relative">
            <select
              value={repositoryId ?? ""}
              onChange={(event) => handleRepositoryChange(event.target.value)}
              className="w-full appearance-none rounded-lg border border-[#2a3a50] bg-[#0b1320] px-3 py-2.5 pr-9 text-xs text-slate-200 outline-none focus:border-blue-500"
            >
              {repositories.map((repository: Repository) => (
                <option key={repository.id} value={repository.id}>
                  {repository.full_name}
                </option>
              ))}
            </select>
            <ChevronDown
              size={14}
              className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500"
            />
          </div>
        </div>

        <div className="flex min-w-[180px] flex-1 flex-col gap-1">
          <label className="text-[10px] uppercase tracking-wider text-slate-500">
            Ingestion
          </label>
          <div className="relative">
            <select
              value={ingestionId ?? ""}
              onChange={(event) => handleIngestionChange(event.target.value)}
              disabled={ingestionsQuery.isPending || ingestions.length === 0}
              className="w-full appearance-none rounded-lg border border-[#2a3a50] bg-[#0b1320] px-3 py-2.5 pr-9 text-xs text-slate-200 outline-none focus:border-blue-500 disabled:opacity-50"
            >
              {ingestions.map((ingestion: Ingestion) => (
                <option key={ingestion.id} value={ingestion.id}>
                  #{ingestion.id} · {ingestion.branch_name ?? "unknown"} ·{" "}
                  {ingestion.status}
                </option>
              ))}
            </select>
            <ChevronDown
              size={14}
              className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500"
            />
          </div>
        </div>

        <button
          onClick={refreshGraph}
          disabled={graphQuery.isFetching || ingestionId === null}
          className="mt-4 flex h-9 items-center gap-2 rounded-lg border border-[#2a3a50] px-3 text-xs text-slate-300 transition hover:bg-[#1a2638] disabled:opacity-50"
        >
          <RefreshCw
            size={13}
            className={graphQuery.isFetching ? "animate-spin" : ""}
          />
          Refresh
        </button>
      </div>

      {ingestionsQuery.isError && (
        <div className="rounded-lg border border-rose-500/20 bg-rose-500/5 p-3 text-xs text-rose-300">
          Could not load ingestions: {ingestionsQuery.error.message}
        </div>
      )}

      {!ingestionsQuery.isPending && ingestions.length === 0 && (
        <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-4 text-xs text-amber-300">
          No ingestion records found for this repository. Run an ingestion
          before opening the graph.
        </div>
      )}

      {ingestionId !== null && (
        <>
        <div className="space-y-3">
  <div className="flex flex-wrap items-center justify-between gap-3">
    <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400">
      {[
        ["file", "Files"],
        ["class", "Classes"],
        ["function", "Functions"],
      ].map(([type, label]) => (
        <span key={type} className="flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full"
            style={{
              backgroundColor: NODE_COLORS[type],
            }}
          />
          {label}
        </span>
      ))}
    </div>

    <div className="text-[11px] tabular-nums text-slate-500">
      {nodes.length} loaded / {totalNodes} total nodes ·{" "}
      {visibleEdges.length} visible relationships
    </div>
  </div>

  <div className="flex flex-wrap items-center gap-2">
    <span className="mr-1 text-[10px] uppercase tracking-wider text-slate-500">
      Relationships
    </span>

    {RELATIONSHIP_TYPES.map((type) => {
      const active = activeRelationships.has(type);
      const color = RELATIONSHIP_COLORS[type];

      return (
        <button
          key={type}
          onClick={() => {
            setActiveRelationships((current) => {
              const next = new Set(current);

              if (next.has(type)) {
                next.delete(type);
              } else {
                next.add(type);
              }

              return next;
            });
          }}
          aria-pressed={active}
          className="rounded-md border px-2.5 py-1.5 text-[10px] font-medium transition"
          style={{
            borderColor: active ? `${color}80` : "#253247",
            backgroundColor: active ? `${color}15` : "transparent",
            color: active ? color : "#64748b",
          }}
        >
          {type.replaceAll("_", " ")}
        </button>
      );
    })}

    <button
      onClick={() =>
        setActiveRelationships(new Set(RELATIONSHIP_TYPES))
      }
      className="ml-auto text-[10px] text-slate-500 transition hover:text-slate-200"
    >
      Show all
    </button>
  </div>
</div>
         

          {graphQuery.isPending ? (
            <div className="flex min-h-[540px] items-center justify-center gap-2 rounded-xl border border-[#253247] bg-[#0b1320] text-sm text-slate-400">
              <Loader2 size={17} className="animate-spin" />
              Building dependency graph...
            </div>
          ) : graphQuery.isError ? (
            <div className="rounded-xl border border-rose-500/20 bg-rose-500/5 p-5 text-sm text-rose-300">
              Failed to load graph: {graphQuery.error.message}
            </div>
          ) : nodes.length === 0 ? (
            <div className="flex min-h-[420px] flex-col items-center justify-center rounded-xl border border-[#253247] bg-[#0b1320] text-center">
              <CircleAlert size={24} className="mb-3 text-slate-500" />
              <div className="text-sm text-slate-300">
                No graph nodes returned
              </div>
              <p className="mt-2 text-xs text-slate-500">
                Check that this ingestion has been synchronized to Neo4j.
              </p>
            </div>
          ) : (
            <div className="overflow-hidden rounded-xl border border-[#253247] bg-[#0b1320]">
              <div className="flex flex-wrap items-center gap-2 border-b border-[#253247] p-3">
                <div className="relative min-w-[200px] flex-1">
                  <Search
                    size={14}
                    className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
                  />
                  <input
                    value={search}
                    onChange={(event) => {
                        setSearch(event.target.value);
                        setRevealedNodeIds(new Set());
                        }}
                    placeholder="Search loaded nodes..."
                    className="w-full rounded-lg border border-[#253247] bg-[#101827] py-2 pl-9 pr-3 text-xs text-slate-200 outline-none placeholder:text-slate-600 focus:border-blue-500"
                  />
                </div>

                <button
                  onClick={expandSelectedNode}
                  disabled={!selectedNode || expanding}
                  className="flex items-center gap-2 rounded-lg bg-blue-500 px-3 py-2 text-xs font-medium text-white transition hover:bg-blue-400 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {expanding ? (
                    <Loader2 size={13} className="animate-spin" />
                  ) : (
                    <GitBranch size={13} />
                  )}
                  Expand neighbors
                </button>

                                <button
                onClick={() =>
                    fitView({
                    duration: 500,
                    padding: 0.15,
                    })
                }
                className="flex items-center gap-2 rounded-lg border border-[#2a3a50] px-3 py-2 text-xs text-slate-300 transition hover:bg-[#172337]"
                >
                <Network size={13} />
                Fit graph
                </button>

                {hasMore && (
                  <button
                    onClick={loadMore}
                    disabled={loadingMore}
                    className="flex items-center gap-2 rounded-lg border border-[#2a3a50] px-3 py-2 text-xs text-slate-300 transition hover:bg-[#172337] disabled:opacity-50"
                  >
                    {loadingMore ? (
                      <Loader2 size={13} className="animate-spin" />
                    ) : (
                      <ChevronRight size={13} />
                    )}
                    Load more nodes
                  </button>
                )}
              </div>

              <div className="grid min-h-[620px] grid-cols-1 lg:grid-cols-[minmax(0,1fr)_290px]">
                <div className="relative min-h-[620px]">
                  <ReactFlow
                    nodes={visibleNodes}
                    edges={visibleEdges}
                    onNodesChange={onNodesChange}
                    onEdgesChange={onEdgesChange}
                    onNodeClick={(_, node) => {
                        setSelectedNodeId(node.id);
                        setSelectedRelationship(null);
                        }}
                        onEdgeClick={(_, edge) => {
                        const original = edge.data?.original as GraphEdge | undefined;

                        if (original) {
                            setSelectedRelationship(original);
                            setSelectedNodeId(null);
                        }
                        }}
                                            nodeTypes={nodeTypes}
                    fitView
                    fitViewOptions={{  padding: 0.15, maxZoom: 0.8  }}
                    minZoom={0.08}
                    maxZoom={1.8}
                    defaultEdgeOptions={{ type: "smoothstep" }}
                    proOptions={{ hideAttribution: true }}
                  >
                    <Background color="#263449" gap={22} size={1} />
                    <Controls
                      className="!overflow-hidden !rounded-lg !border !border-[#2a3a50] !bg-[#101827] [&>button]:!border-[#2a3a50] [&>button]:!bg-[#101827] [&>button]:!fill-slate-300"
                    />
                    <MiniMap
                      nodeColor={(node) =>
                        NODE_COLORS[
                          (node.data as ExplorerNodeData).nodeType
                        ] ?? "#64748b"
                      }
                      maskColor="rgba(5, 10, 20, 0.7)"
                      className="!border !border-[#2a3a50] !bg-[#101827]"
                    />
                  </ReactFlow>
                </div>
                <aside className="min-h-[300px] border-t border-[#253247] bg-[#0e1725] lg:border-l lg:border-t-0">
  <div className="flex h-11 items-center justify-between border-b border-[#253247] px-4">
    <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
      {selectedRelationship
        ? "Relationship inspector"
        : "Node inspector"}
    </span>

    {selectedRelationship && (
      <button
        onClick={() => setSelectedRelationship(null)}
        className="rounded-md p-1 text-slate-500 transition hover:bg-[#253247] hover:text-slate-200"
        title="Close relationship inspector"
      >
        <X size={14} />
      </button>
    )}
  </div>

  {selectedRelationship ? (
 <RelationshipInspector
  edge={selectedRelationship}
  graphNodes={nodes.map((node) => node.data.original)}
  repositoryUrl={selectedRepository?.html_url}
  commitSha={selectedIngestion?.commit_sha}
  repositoryId={repositoryId}
  ingestionId={ingestionId}
/>
  ) : (
    <NodeInspector
     node={selectedNode}
    repositoryId={repositoryId!}
    ingestionId={ingestionId}
    repositoryUrl={selectedRepository?.html_url}
    commitSha={selectedIngestion?.commit_sha}
    />
  )}
</aside>

            
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}




export function DependencyExplorer() {
  return (
    <ReactFlowProvider>
      <DependencyExplorerContent />
    </ReactFlowProvider>
  );
}
