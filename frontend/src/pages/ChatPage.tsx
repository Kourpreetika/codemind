import { useEffect, useRef, useState, type FormEvent } from "react";

import { Alert, EmptyState } from "../components/Alert";
import { AnimationImage } from "../components/AnimationImage";
import { PageHeader } from "../components/PageHeader";
import { SourceEditor } from "../components/SourceEditor";
import {
  askQuestion,
  clearHistory,
  deleteHistoryItem,
  listHistory,
  type ChatCitation,
  type HistorySession,
} from "../services/chat";
import { listRepositories, readFile } from "../services/repositories";
import type { FileContent, RepositorySummary } from "../types/repository";
import { fieldClass, primaryButtonClass } from "../ui";

const SUGGESTIONS = [
  "What does this repository do?",
  "Where is the main entry point?",
  "How is data saved?",
];

export function ChatPage() {
  const [repositories, setRepositories] = useState<RepositorySummary[]>([]);
  const [repositoryId, setRepositoryId] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState<string | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [citations, setCitations] = useState<ChatCitation[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<number | null>(null);
  const [history, setHistory] = useState<HistorySession[]>([]);
  const [loading, setLoading] = useState(true);
  const [asking, setAsking] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const answerRef = useRef<HTMLElement | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [openFile, setOpenFile] = useState<FileContent | null>(null);
  const [highlight, setHighlight] = useState<{ start: number; end: number } | null>(null);
  const [editorError, setEditorError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    listRepositories()
      .then((items) => {
        if (cancelled) {
          return;
        }
        setRepositories(items);
        const ready = items.find((item) => item.indexing_status === "ready");
        setRepositoryId(ready?.id ?? null);
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : "Could not load repositories.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (repositoryId === null) {
      return;
    }
    let cancelled = false;
    listHistory(repositoryId)
      .then((items) => {
        if (!cancelled) {
          setHistory(items);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHistory([]);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, answer]);

  const readyRepositories = repositories.filter((item) => item.indexing_status === "ready");

  useEffect(() => {
    if (answer && answerRef.current) {
      answerRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [answer, activeSessionId]);

  async function submit(text: string) {
    const trimmed = text.trim();
    if (repositoryId === null || trimmed.length === 0) {
      return;
    }
    setAsking(true);
    setError(null);
    setCopied(false);
    setAsked(trimmed);
    setAnswer(null);
    setCitations([]);
    setOpenFile(null);
    setHighlight(null);
    try {
      const response = await askQuestion(repositoryId, trimmed);
      setAnswer(response.answer);
      setCitations(response.citations);
      setActiveSessionId(response.session_id);
      setQuestion("");
    } catch (reason: unknown) {
      setAnswer(null);
      setCitations([]);
      setActiveSessionId(null);
      setQuestion(trimmed);
      setError(reason instanceof Error ? reason.message : "The question failed.");
    } finally {
      setAsking(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(question);
  }

  async function openPath(path: string, range: { start: number; end: number } | null) {
    if (repositoryId === null) {
      return;
    }
    setEditorError(null);
    try {
      const content = await readFile(repositoryId, path);
      setOpenFile(content);
      setHighlight(range);
    } catch (reason: unknown) {
      setEditorError(reason instanceof Error ? reason.message : "Could not open that file.");
    }
  }

  function openHistory(item: HistorySession) {
    const user = item.messages.find((message) => message.role === "user");
    const assistant = [...item.messages].reverse().find((message) => message.role === "assistant");
    setAsked(user?.content ?? item.title);
    setAnswer(assistant?.content ?? null);
    setCitations(assistant?.citations ?? []);
    setActiveSessionId(item.id);
    setCopied(false);
    setOpenFile(null);
    setHighlight(null);
  }

  function clearAnswer() {
    setAsked(null);
    setAnswer(null);
    setCitations([]);
    setActiveSessionId(null);
    setCopied(false);
    setOpenFile(null);
    setHighlight(null);
  }

  async function removeOne(item: HistorySession) {
    setError(null);
    try {
      await deleteHistoryItem(item.id);
      setHistory((current) => current.filter((entry) => entry.id !== item.id));
      if (activeSessionId === item.id) {
        clearAnswer();
      }
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Could not delete that question.");
    }
  }

  async function removeAll() {
    if (repositoryId === null) {
      return;
    }
    setClearing(true);
    setError(null);
    try {
      await clearHistory(repositoryId);
      setHistory([]);
      clearAnswer();
      setConfirmClear(false);
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Could not delete the history.");
    } finally {
      setClearing(false);
    }
  }

  return (
    <div className="cm-stage flex flex-col gap-8">
      <PageHeader
        kicker="Workspace"
        title="Chat"
        lede="Ask a question about a ready repository. The reply answers that question."
        action={<AnimationImage scene="ask" size="sm" />}
      />

      {error ? <Alert>{error}</Alert> : null}

      {loading ? (
        <p className="text-sm text-mute" role="status">
          Loading repositories…
        </p>
      ) : null}

      {!loading && readyRepositories.length === 0 ? (
        <EmptyState>Connect a repository and wait until it is ready.</EmptyState>
      ) : null}

      {readyRepositories.length > 0 ? (
        <form onSubmit={onSubmit} className="flex flex-col gap-3">
          <label className="sr-only" htmlFor="chat-repository">
            Repository
          </label>
          <select
            id="chat-repository"
            value={repositoryId ?? ""}
            onChange={(event) => {
              setRepositoryId(Number(event.target.value));
              setConfirmClear(false);
              clearAnswer();
            }}
            className={fieldClass}
          >
            {readyRepositories.map((item) => (
              <option key={item.id} value={item.id}>
                {item.owner}/{item.name}
              </option>
            ))}
          </select>
          <label className="sr-only" htmlFor="chat-question">
            Question
          </label>
          <textarea
            id="chat-question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                if (!asking && question.trim().length > 0) {
                  void submit(question);
                }
              }
            }}
            required
            rows={3}
            placeholder="Ask what the code does, where a symbol is, or why an error might happen"
            className={`${fieldClass} min-h-24`}
          />
          <p className="text-xs text-mute">Press Enter to ask. Shift+Enter starts a new line.</p>
          <div className="flex flex-wrap gap-2">
            {SUGGESTIONS.map((suggestion) => (
              <button
                key={suggestion}
                type="button"
                disabled={asking}
                onClick={() => void submit(suggestion)}
                className="border border-line px-3 py-2 text-left text-xs text-mute hover:border-copper hover:bg-panel hover:text-ivory disabled:opacity-60"
              >
                {suggestion}
              </button>
            ))}
          </div>
          <button
            type="submit"
            disabled={asking || repositoryId === null}
            className={primaryButtonClass}
          >
            {asking ? "Answering…" : "Ask"}
          </button>
        </form>
      ) : null}

      {asked ? (
        <section key={asked} ref={answerRef} className="cm-swap max-w-3xl border border-line bg-panel px-5 py-5">
          <p className="font-serif text-2xl leading-snug text-ivory">{asked}</p>
          {asking ? (
            <p className="cm-wait mt-3 text-sm text-ivory" role="status">
              Answering…
            </p>
          ) : null}
          {answer ? (
            <>
              <div className="mt-3 flex items-center justify-between gap-3">
                <h2 className="font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">Answer</h2>
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard.writeText(answer).then(() => setCopied(true));
                  }}
                  className="min-h-11 px-2 text-sm text-mute hover:text-ivory"
                >
                  {copied ? "Copied" : "Copy answer"}
                </button>
              </div>
              <div className="mt-3 flex flex-col gap-4">
                {answer.split(/\n\n+/).map((paragraph, index) => (
                  <p key={index} className="text-[0.98rem] leading-7 text-ivory">
                    {paragraph}
                  </p>
                ))}
              </div>
              {citations.length > 0 ? (
                <p className="mt-4 text-sm text-mute">
                  Source:{" "}
                  {citations
                    .filter((citation, index) => citations.findIndex((item) => item.file_path === citation.file_path) === index)
                    .map((citation, index) => (
                      <button
                        key={citation.file_path}
                        type="button"
                        onClick={() =>
                          void openPath(citation.file_path, {
                            start: citation.start_line,
                            end: citation.end_line,
                          })
                        }
                        className="text-ivory hover:text-copper"
                      >
                        {index > 0 ? ", " : ""}
                        {citation.file_path}
                      </button>
                    ))}
                </p>
              ) : null}
            </>
          ) : null}
        </section>
      ) : readyRepositories.length > 0 ? (
        <EmptyState>Ask a question to see the answer.</EmptyState>
      ) : null}

      {editorError ? <Alert>{editorError}</Alert> : null}
      {openFile ? <SourceEditor file={openFile} highlight={highlight} /> : null}

      {history.length > 0 ? (
        <section>
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">Earlier questions</h2>
            {confirmClear ? (
              <span className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={clearing}
                  onClick={() => void removeAll()}
                  className="min-h-11 px-2 text-sm text-copper hover:text-ivory disabled:opacity-60"
                >
                  {clearing ? "Deleting…" : "Delete all"}
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  className="min-h-11 px-2 text-sm text-mute hover:text-ivory"
                >
                  Cancel
                </button>
              </span>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmClear(true)}
                className="min-h-11 px-2 text-sm text-mute hover:text-ivory"
              >
                Delete history
              </button>
            )}
          </div>
          <ul className="mt-2 flex flex-col">
            {history.map((item) => (
              <li key={item.id} className="flex items-center gap-3 border-b border-line hover:bg-panel">
                <button
                  type="button"
                  onClick={() => openHistory(item)}
                  className={
                    item.id === activeSessionId
                      ? "min-h-11 flex-1 py-2 text-left text-sm text-copper"
                      : "min-h-11 flex-1 py-2 text-left text-sm text-ivory hover:text-copper"
                  }
                >
                  {item.title}
                </button>
                <button
                  type="button"
                  aria-label={`Delete ${item.title}`}
                  onClick={() => void removeOne(item)}
                  className="min-h-11 px-2 text-sm text-mute hover:text-ivory"
                >
                  Delete
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
