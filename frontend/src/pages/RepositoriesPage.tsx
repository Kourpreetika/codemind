import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";

import { Alert, EmptyState } from "../components/Alert";
import { AnimationImage } from "../components/AnimationImage";
import { FolderTree } from "../components/FolderTree";
import { PageHeader } from "../components/PageHeader";
import { SourceEditor } from "../components/SourceEditor";
import {
  connectRepository,
  getRepository,
  listChunks,
  listRepositories,
  readFile,
  reindexRepository,
} from "../services/repositories";
import type { CodeChunk, FileContent, RepositoryDetail, RepositorySummary } from "../types/repository";
import { ACTIVE_STATUSES, STATUS_LABEL } from "../types/repository";
import { fieldClass, primaryButtonClass, quietButtonClass } from "../ui";

export function RepositoriesPage() {
  const [params, setParams] = useSearchParams();
  const selectedId = numberParam(params.get("selected"));
  const [githubUrl, setGithubUrl] = useState("");
  const [repositories, setRepositories] = useState<RepositorySummary[]>([]);
  const [detail, setDetail] = useState<RepositoryDetail | null>(null);
  const [file, setFile] = useState<FileContent | null>(null);
  const [chunks, setChunks] = useState<CodeChunk[]>([]);
  const [highlight, setHighlight] = useState<{ start: number; end: number } | null>(null);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadList = useCallback(async () => {
    const items = await listRepositories();
    setRepositories(items);
  }, []);

  const loadDetail = useCallback(async (repositoryId: number) => {
    const next = await getRepository(repositoryId);
    setDetail(next);
    return next;
  }, []);

  useEffect(() => {
    let active = true;
    void listRepositories()
      .then((items) => {
        if (active) {
          setRepositories(items);
        }
      })
      .catch((caught: unknown) => {
        if (active) {
          setPageError(caught instanceof Error ? caught.message : "Unable to load repositories.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (selectedId === null) {
      setDetail(null);
      setFile(null);
      setSelectedPath(null);
      setChunks([]);
      setHighlight(null);
      return;
    }
    setFile(null);
    setSelectedPath(null);
    setChunks([]);
    setHighlight(null);
    let active = true;
    void loadDetail(selectedId)
      .then(() => {
        if (!active) {
          return;
        }
      })
      .catch((caught: unknown) => {
        if (active) {
          setPageError(caught instanceof Error ? caught.message : "Unable to load the repository.");
        }
      });
    return () => {
      active = false;
    };
  }, [loadDetail, selectedId]);

  useEffect(() => {
    if (selectedId === null || detail === null || detail.id !== selectedId) {
      return;
    }
    if (!ACTIVE_STATUSES.has(detail.indexing_status)) {
      return;
    }
    const timer = window.setInterval(() => {
      void loadDetail(selectedId)
        .then(() => loadList())
        .catch(() => undefined);
    }, 1500);
    return () => {
      window.clearInterval(timer);
    };
  }, [detail, loadDetail, loadList, selectedId]);

  useEffect(() => {
    if (selectedId === null || selectedPath === null) {
      return;
    }
    let active = true;
    void listChunks(selectedId, selectedPath)
      .then((items) => {
        if (active) {
          setChunks(items);
        }
      })
      .catch(() => {
        if (active) {
          setChunks([]);
        }
      });
    return () => {
      active = false;
    };
  }, [detail?.indexing_status, selectedId, selectedPath]);

  async function onConnect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      const created = await connectRepository(githubUrl);
      setGithubUrl("");
      await loadList();
      setParams({ selected: String(created.id) });
    } catch (caught) {
      setFormError(caught instanceof Error ? caught.message : "Unable to connect the repository.");
    } finally {
      setSubmitting(false);
    }
  }

  async function onReindex() {
    if (selectedId === null) {
      return;
    }
    setFormError(null);
    setSubmitting(true);
    try {
      await reindexRepository(selectedId);
      await loadDetail(selectedId);
      await loadList();
    } catch (caught) {
      setFormError(caught instanceof Error ? caught.message : "Unable to re-index the repository.");
    } finally {
      setSubmitting(false);
    }
  }

  async function onSelectFile(path: string) {
    if (selectedId === null) {
      return;
    }
    setSelectedPath(path);
    setChunks([]);
    setHighlight(null);
    try {
      setFile(await readFile(selectedId, path));
    } catch (caught) {
      setPageError(caught instanceof Error ? caught.message : "Unable to read that file.");
    }
  }

  const status = detail?.indexing_status ?? "";

  return (
    <div className="cm-stage mx-auto flex max-w-6xl flex-col gap-8">
      <PageHeader
        kicker="Index"
        title="Repositories"
        lede="Connect a public GitHub repository. CodeMind indexes its source so you can search it and ask questions about it."
        action={<AnimationImage scene="connect" size="sm" />}
      />

      <form onSubmit={(event) => void onConnect(event)} className="flex flex-col gap-3 sm:flex-row">
        <label className="sr-only" htmlFor="github-url">
          GitHub repository URL
        </label>
        <input
          id="github-url"
          name="github-url"
          type="url"
          required
          value={githubUrl}
          onChange={(event) => {
            setGithubUrl(event.target.value);
          }}
          placeholder="https://github.com/owner/repository"
          className={`${fieldClass} min-w-0 flex-1`}
        />
        <button
          type="submit"
          disabled={submitting}
          className={primaryButtonClass}
        >
          Connect repository
        </button>
      </form>

      {formError ? <Alert>{formError}</Alert> : null}
      {pageError ? <Alert>{pageError}</Alert> : null}

      <div className="grid gap-4 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <aside className="border-t border-line">
          <h2 className="py-3 font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">Connected</h2>
          {repositories.length === 0 ? (
            <p className="pb-4 text-sm text-mute">No repositories yet.</p>
          ) : (
            <ul>
              {repositories.map((repository) => {
                const selected = repository.id === selectedId;
                return (
                  <li key={repository.id} className="border-b border-line">
                    <button
                      type="button"
                      onClick={() => {
                        setFile(null);
                        setSelectedPath(null);
                        setParams({ selected: String(repository.id) });
                      }}
                      className={
                        selected
                          ? "w-full border-l-2 border-copper bg-panel py-3 pl-3 text-left"
                          : "w-full border-l-2 border-transparent py-3 pl-3 text-left hover:border-copper hover:bg-panel"
                      }
                      aria-current={selected ? "true" : undefined}
                    >
                      <span className="block text-sm text-ivory">
                        {repository.owner}/{repository.name}
                      </span>
                      <span
                        className={`mt-1 block font-mono text-[0.68rem] uppercase tracking-wider ${
                          repository.indexing_status === "ready" ? "text-sage" : "text-warn"
                        }`}
                      >
                        {STATUS_LABEL[repository.indexing_status] ?? repository.indexing_status}
                        {" · "}
                        {repository.file_count} {repository.file_count === 1 ? "file" : "files"}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </aside>

        {detail ? (
          <section className="flex flex-col gap-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="font-serif text-3xl text-ivory">
                  {detail.owner}/{detail.name}
                </h2>
                <p className="mt-1 font-mono text-xs text-mute">{detail.github_url}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  void onReindex();
                }}
                disabled={submitting || ACTIVE_STATUSES.has(status)}
                className={quietButtonClass}
              >
                Re-index
              </button>
            </div>
            <dl className="grid grid-cols-2 gap-x-6 sm:grid-cols-5">
              <Info label="Status" value={STATUS_LABEL[status] ?? status} />
              <Info label="Branch" value={detail.branch} />
              <Info label="Commit" value={detail.commit_hash ? detail.commit_hash.slice(0, 7) : "Pending"} />
              <Info label="Chunks" value={String(detail.chunk_count)} />
              <Info label="Embedded" value={String(detail.embedded_count)} />
            </dl>
            {detail.error_message ? (
              <p className="border-l-2 border-warn px-4 py-3 text-sm text-warn" role="status">
                {detail.error_message}
              </p>
            ) : null}
            {ACTIVE_STATUSES.has(status) ? (
              <p className="text-sm text-mute" role="status">
                {STATUS_LABEL[status]}. This page refreshes until indexing finishes.
              </p>
            ) : null}
            {status === "parsed" ? (
              <p className="text-sm text-mute">
                Symbols are stored. Re-index to create embeddings.
              </p>
            ) : null}
            <LanguageList distribution={detail.structure.language_distribution} />
            <PathGroup title="Configuration" paths={detail.structure.configuration_files} onOpen={(path) => void onSelectFile(path)} />
            <PathGroup title="Entry points" paths={detail.structure.entry_points} onOpen={(path) => void onSelectFile(path)} />
            <PathGroup title="API files" paths={detail.structure.api_files} onOpen={(path) => void onSelectFile(path)} />
            <PathGroup title="Database files" paths={detail.structure.database_files} onOpen={(path) => void onSelectFile(path)} />
            <SkipList skipped={detail.skipped} />
            <div className="grid gap-4 xl:grid-cols-[16rem_minmax(0,1fr)]">
              <div className="border-t border-line pt-4">
                <h3 className="mb-2 font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">Files</h3>
                {detail.structure.folder_tree.length === 0 ? (
                  <p className="text-sm text-mute">No indexed files yet.</p>
                ) : (
                  <FolderTree
                    nodes={detail.structure.folder_tree}
                    selectedPath={selectedPath}
                    onSelectFile={(path) => {
                      void onSelectFile(path);
                    }}
                  />
                )}
              </div>
              <div className="flex flex-col gap-4">
                {file ? (
                  <SourceEditor file={file} highlight={highlight} />
                ) : (
                  <EmptyState>Select a file to read it.</EmptyState>
                )}
                <SymbolList
                  chunks={chunks}
                  status={status}
                  fileSelected={file !== null}
                  highlight={highlight}
                  onSelect={(chunk) => setHighlight({ start: chunk.start_line, end: chunk.end_line })}
                />
              </div>
            </div>
          </section>
        ) : (
          <EmptyState>Choose a repository or connect one.</EmptyState>
        )}
      </div>
    </div>
  );
}

function SymbolList({
  chunks,
  status,
  fileSelected,
  highlight,
  onSelect,
}: {
  chunks: CodeChunk[];
  status: string;
  fileSelected: boolean;
  highlight: { start: number; end: number } | null;
  onSelect: (chunk: CodeChunk) => void;
}) {
  if (!fileSelected) {
    return null;
  }
  if (chunks.length === 0) {
    if (status === "analyzed") {
      return (
        <p className="text-sm text-mute">
          This snapshot has not been parsed. Re-index to extract symbols.
        </p>
      );
    }
    if (status === "parsed" || status === "ready") {
      return <p className="text-sm text-mute">No symbols were stored for this file.</p>;
    }
    return null;
  }
  return (
    <section>
      <h3 className="font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">Symbols</h3>
      <ul className="mt-2 max-h-64 space-y-1 overflow-auto">
        {chunks.map((chunk) => {
          const selected = highlight?.start === chunk.start_line && highlight.end === chunk.end_line;
          const name = chunk.symbol_name ?? chunk.symbol_type;
          const label = chunk.parent_name ? `${chunk.parent_name}.${name}` : name;
          return (
            <li key={chunk.id}>
              <button
                type="button"
                aria-pressed={selected}
                onClick={() => onSelect(chunk)}
                className={`flex min-h-11 w-full items-center justify-between gap-3 border-l-2 px-3 text-left text-xs ${
                  selected ? "border-copper bg-panel text-ivory" : "border-transparent text-mute hover:bg-panel hover:text-ivory"
                }`}
              >
                <span className="truncate font-mono">{label}</span>
                <span className="shrink-0 text-mute">
                  {chunk.symbol_type} · {chunk.start_line}–{chunk.end_line}
                  {chunk.embedded ? " · embedded" : ""}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-t border-line py-3">
      <dt className="text-xs text-mute">{label}</dt>
      <dd className="mt-1 font-mono text-sm text-ivory">{value}</dd>
    </div>
  );
}

function LanguageList({ distribution }: { distribution: Record<string, number> }) {
  const entries = Object.entries(distribution);
  if (entries.length === 0) {
    return null;
  }
  return (
    <ul className="flex flex-wrap gap-2">
      {entries.map(([language, count]) => (
        <li key={language} className="border border-line px-2 py-1 font-mono text-xs text-ivory">
          {language} {count}
        </li>
      ))}
    </ul>
  );
}

function PathGroup({ title, paths, onOpen }: { title: string; paths: string[]; onOpen: (path: string) => void }) {
  if (paths.length === 0) {
    return null;
  }
  return (
    <section>
      <h3 className="font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">{title}</h3>
      <ul className="mt-2 space-y-1">
        {paths.slice(0, 8).map((path) => (
          <li key={path}>
            <button
              type="button"
              onClick={() => onOpen(path)}
              className="font-mono text-xs text-mute hover:text-copper"
            >
              {path}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function SkipList({ skipped }: { skipped: Record<string, number> }) {
  const entries = Object.entries(skipped).filter(([, count]) => count > 0);
  if (entries.length === 0) {
    return null;
  }
  return (
    <p className="text-sm text-mute">
      Skipped during filtering:{" "}
      {entries.map(([reason, count]) => `${count} ${reason}`).join(", ")}.
    </p>
  );
}

function numberParam(value: string | null): number | null {
  if (!value) {
    return null;
  }
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}
