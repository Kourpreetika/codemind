import { readError } from "./http";

export interface SearchHit {
  chunk_id: number;
  file_path: string;
  symbol_name: string | null;
  symbol_type: string;
  parent_name: string | null;
  language: string;
  start_line: number;
  end_line: number;
  code_content: string;
  score: number;
  semantic_score: number;
  keyword_score: number;
  hybrid_score: number;
  semantic_similarity: number;
  rerank_score: number | null;
}

export interface SearchResponse {
  repository_id: number;
  query: string;
  items: SearchHit[];
}

export async function searchRepository(repositoryId: number, query: string): Promise<SearchResponse> {
  const response = await fetch(`/api/repositories/${repositoryId}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as SearchResponse;
}
