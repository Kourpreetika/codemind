import { useEffect, useState, type FormEvent } from "react";

import { Alert, EmptyState } from "../components/Alert";
import { AnimationImage } from "../components/AnimationImage";
import { PageHeader } from "../components/PageHeader";
import { listRepositories } from "../services/repositories";
import { searchRepository, type SearchHit } from "../services/search";
import { ACTIVE_STATUSES, STATUS_LABEL, type RepositorySummary } from "../types/repository";
import { fieldClass, primaryButtonClass } from "../ui";

export function SearchPage() {
  const [repositories, setRepositories] = useState<RepositorySummary[]>([]);
  const [repositoryId, setRepositoryId] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const items = await listRepositories();
        if (cancelled) {
          return;
        }
        setRepositories(items);
        setRepositoryId((current) => {
          const ready = items.filter((item) => item.indexing_status === "ready");
          if (current !== null && ready.some((item) => item.id === current)) {
            return current;
          }
          return ready[0]?.id ?? null;
        });
      } catch (reason: unknown) {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : "Could not load repositories.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void load();
    const timer = window.setInterval(() => {
      void load();
    }, 4000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  const readyRepositories = repositories.filter((item) => item.indexing_status === "ready");
  const indexingRepositories = repositories.filter((item) => ACTIVE_STATUSES.has(item.indexing_status));

  async function onSearch(event: FormEvent) {
    event.preventDefault();
    if (repositoryId === null) {
      return;
    }
    setSearching(true);
    setError(null);
    try {
      const response = await searchRepository(repositoryId, query);
      setHits(response.items);
    } catch (reason: unknown) {
      setHits(null);
      setError(reason instanceof Error ? reason.message : "Search failed.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="cm-stage mx-auto flex max-w-5xl flex-col gap-8">
      <PageHeader
        kicker="Retrieval"
        title="Search"
        lede="Search a ready repository by meaning and by symbol name. Results are stored chunks with file paths and line numbers."
        action={<AnimationImage scene="search" size="sm" />}
      />

      {error ? <Alert>{error}</Alert> : null}

      {loading ? (
        <p className="text-sm text-mute" role="status">
          Loading repositories…
        </p>
      ) : null}

      {!loading && readyRepositories.length === 0 ? (
        <EmptyState>
          {indexingRepositories.length > 0
            ? `${indexingRepositories
                .map((item) => `${item.owner}/${item.name} is ${STATUS_LABEL[item.indexing_status] ?? item.indexing_status}`)
                .join(". ")}. Search opens when that finishes.`
            : "Connect a repository and wait until it is ready."}
        </EmptyState>
      ) : null}

      {readyRepositories.length > 0 ? (
        <form onSubmit={(event) => void onSearch(event)} className="flex flex-col gap-3">
          <div className="flex flex-col gap-3 sm:flex-row">
            <label className="sr-only" htmlFor="search-repository">
              Repository
            </label>
            <select
              id="search-repository"
              value={repositoryId ?? ""}
              onChange={(event) => {
                setRepositoryId(Number(event.target.value));
                setHits(null);
              }}
              className={`${fieldClass} sm:w-56`}
            >
              {readyRepositories.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.owner}/{item.name}
                </option>
              ))}
            </select>
            <label className="sr-only" htmlFor="search-query">
              Search query
            </label>
            <input
              id="search-query"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              required
              placeholder="Function name or a description of the code"
              className={`${fieldClass} min-w-0 flex-1`}
            />
            <button
              type="submit"
              disabled={searching || repositoryId === null}
              className={primaryButtonClass}
            >
              {searching ? "Searching…" : "Search"}
            </button>
          </div>
        </form>
      ) : null}

      {hits ? <SearchResults key={hits.map((hit) => hit.chunk_id).join("-")} hits={hits} /> : null}
    </div>
  );
}

function SearchResults({ hits }: { hits: SearchHit[] }) {
  const [openId, setOpenId] = useState<number | null>(hits[0]?.chunk_id ?? null);
  if (hits.length === 0) {
    return <EmptyState>No matching chunks.</EmptyState>;
  }
  return (
    <ol className="cm-list border-t border-line">
      {hits.map((hit, index) => {
        const open = hit.chunk_id === openId;
        return (
          <li key={hit.chunk_id} className="border-b border-line">
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpenId(open ? null : hit.chunk_id)}
              className="flex w-full flex-wrap items-baseline justify-between gap-2 py-4 text-left hover:bg-panel"
            >
              <p className="text-sm text-ivory">
                <span className="font-mono text-copper">{index + 1}.</span> {hit.file_path}
                {hit.symbol_name ? ` · ${hit.symbol_name}` : ""}
                <span className="text-mute">
                  {" "}
                  · {hit.start_line}–{hit.end_line}
                </span>
              </p>
              <p className="font-mono text-xs uppercase tracking-wider text-mute">{open ? "Hide" : "Show"}</p>
            </button>
            {open ? (
              <div className="cm-reveal">
                <p className="font-mono text-[0.68rem] uppercase tracking-wider text-mute">
                  {hit.symbol_type}
                  {hit.rerank_score === null ? "" : " · reranked"}
                  {" · "}
                  semantic {hit.semantic_score.toFixed(2)} · keyword {hit.keyword_score.toFixed(2)}
                </p>
                <pre className="mt-3 overflow-x-auto whitespace-pre-wrap pb-4 font-mono text-xs leading-5 text-mute">
                  {hit.code_content}
                </pre>
              </div>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}
