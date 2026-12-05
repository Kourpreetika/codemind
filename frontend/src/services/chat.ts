import { readError } from "./http";

export interface ChatCitation {
  file_path: string;
  symbol_name: string | null;
  start_line: number;
  end_line: number;
  language: string;
  code_content: string;
}

export interface ChatResponse {
  session_id: number;
  message_id: number;
  task: string;
  answer: string;
  citations: ChatCitation[];
}

export interface HistoryMessage {
  id: number;
  role: string;
  content: string;
  citations: ChatCitation[];
  created_at: string;
}

export interface HistorySession {
  id: number;
  repository_id: number;
  title: string;
  created_at: string;
  messages: HistoryMessage[];
}

export async function askQuestion(repositoryId: number, message: string): Promise<ChatResponse> {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repository_id: repositoryId, message }),
  });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as ChatResponse;
}

export async function listHistory(repositoryId: number): Promise<HistorySession[]> {
  const response = await fetch(`/api/chat/history?repository_id=${repositoryId}`);
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  const payload = (await response.json()) as { items: HistorySession[] };
  return payload.items;
}

export async function clearHistory(repositoryId: number): Promise<void> {
  const response = await fetch(`/api/chat/history?repository_id=${repositoryId}`, { method: "DELETE" });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
}

export async function deleteHistoryItem(sessionId: number): Promise<void> {
  const response = await fetch(`/api/chat/history/${sessionId}`, { method: "DELETE" });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
}
