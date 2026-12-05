import type {
  CodeChunk,
  FileContent,
  IndexedFile,
  RepositoryDetail,
  RepositorySummary,
} from "../types/repository";
import { readError } from "./http";

export async function connectRepository(githubUrl: string): Promise<RepositorySummary> {
  const response = await fetch("/api/repositories/connect", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ github_url: githubUrl }),
  });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as RepositorySummary;
}

export async function reindexRepository(repositoryId: number): Promise<RepositorySummary> {
  const response = await fetch(`/api/repositories/${repositoryId}/reindex`, { method: "POST" });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as RepositorySummary;
}

export async function listRepositories(): Promise<RepositorySummary[]> {
  const response = await fetch("/api/repositories");
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  const payload = (await response.json()) as { items: RepositorySummary[] };
  return payload.items;
}

export async function getRepository(repositoryId: number): Promise<RepositoryDetail> {
  const response = await fetch(`/api/repositories/${repositoryId}`);
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as RepositoryDetail;
}

export async function listFiles(repositoryId: number): Promise<IndexedFile[]> {
  const response = await fetch(`/api/repositories/${repositoryId}/files?limit=500`);
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  const payload = (await response.json()) as { items: IndexedFile[] };
  return payload.items;
}

export async function listChunks(repositoryId: number, filePath: string): Promise<CodeChunk[]> {
  const query = new URLSearchParams({ file_path: filePath, limit: "200" });
  const response = await fetch(`/api/repositories/${repositoryId}/chunks?${query.toString()}`);
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  const payload = (await response.json()) as { items: CodeChunk[] };
  return payload.items;
}

export async function readFile(repositoryId: number, path: string): Promise<FileContent> {
  const query = new URLSearchParams({ path });
  const response = await fetch(`/api/repositories/${repositoryId}/file?${query.toString()}`);
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as FileContent;
}
