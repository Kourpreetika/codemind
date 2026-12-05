export interface RepositorySummary {
  id: number;
  name: string;
  owner: string;
  github_url: string;
  branch: string;
  commit_hash: string | null;
  indexing_status: string;
  error_message: string | null;
  file_count: number;
  created_at: string;
  updated_at: string;
  last_indexed_at: string | null;
}

export interface TreeNode {
  name: string;
  path: string;
  type: "directory" | "file";
  children?: TreeNode[];
}

export interface StructureReport {
  file_count: number;
  language_distribution: Record<string, number>;
  configuration_files: string[];
  entry_points: string[];
  frontend_directories: string[];
  backend_directories: string[];
  database_files: string[];
  api_files: string[];
  folder_tree: TreeNode[];
}

export interface RepositoryDetail extends RepositorySummary {
  skipped: Record<string, number>;
  chunk_count: number;
  embedded_count: number;
  structure: StructureReport;
}

export interface RepositoryStatus {
  id: number;
  indexing_status: string;
  error_message: string | null;
  branch: string;
  commit_hash: string | null;
  file_count: number;
  skipped: Record<string, number>;
  updated_at: string;
  last_indexed_at: string | null;
}

export interface IndexedFile {
  id: number;
  file_path: string;
  language: string;
  file_size: number;
  total_lines: number;
  parse_strategy: string;
}

export interface FileContent {
  file_path: string;
  language: string;
  total_lines: number;
  parse_strategy: string;
  content: string;
}

export interface CodeChunk {
  id: number;
  file_path: string;
  symbol_name: string | null;
  symbol_type: string;
  parent_name: string | null;
  language: string;
  start_line: number;
  end_line: number;
  embedded: boolean;
  code_content: string;
}

export interface StatsResponse {
  repositories: number;
  files: number;
  chunks: number;
  embedded: number;
  questions: number;
  languages: string[];
  recent_repositories: RepositorySummary[];
}

export const ACTIVE_STATUSES = new Set([
  "pending",
  "cloning",
  "filtering",
  "parsing",
  "embedding",
]);

export const STATUS_LABEL: Record<string, string> = {
  pending: "Waiting",
  cloning: "Cloning repository",
  filtering: "Filtering files",
  analyzed: "Files indexed",
  parsing: "Parsing",
  parsed: "Symbols parsed",
  embedding: "Embedding",
  ready: "Ready",
  failed: "Failed",
};

export const STRATEGY_LABEL: Record<string, string> = {
  pending: "Not parsed",
  python_ast: "Python AST",
  tree_sitter: "Tree-sitter",
  text_fallback: "Text fallback",
  skipped: "Skipped",
};
