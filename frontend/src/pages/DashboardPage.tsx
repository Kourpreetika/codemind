import { RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";

import { Alert } from "../components/Alert";
import { AnimationImage } from "../components/AnimationImage";
import { PageHeader } from "../components/PageHeader";
import { useHealth } from "../hooks/useHealth";
import { useStats } from "../hooks/useStats";
import { primaryButtonClass, quietButtonClass } from "../ui";
import { STATUS_LABEL, type RepositorySummary, type StatsResponse } from "../types/repository";

export function DashboardPage() {
  const { health, error, loading, refresh } = useHealth();
  const statsState = useStats();
  const ready = health?.status === "ok";

  return (
    <div className="cm-stage mx-auto flex max-w-5xl flex-col gap-8">
      <PageHeader
        title="Dashboard"
        lede="See what is indexed, then open it, search it, or ask a question."
        action={
          <button
            type="button"
            onClick={() => {
              void refresh();
              void statsState.refresh();
            }}
            disabled={loading}
            aria-busy={loading}
            className={quietButtonClass}
          >
            <RefreshCw size={16} className={loading ? "mr-2 animate-spin" : "mr-2"} aria-hidden="true" />
            Refresh
          </button>
        }
      />

      {error ? <Alert>{error}</Alert> : null}

      {health ? (
        <div className="flex flex-col gap-10">
          <p className="font-serif text-xl leading-snug text-ivory" role="status">
            {ready
              ? "The index is connected. Pick a repository below."
              : "The API is running, but the database is not fully ready."}
          </p>
          <IndexSummary stats={statsState.stats} error={statsState.error} />
        </div>
      ) : null}

      {loading && !health && !error ? (
        <p className="text-sm text-mute" role="status">
          Checking the API and database…
        </p>
      ) : null}
    </div>
  );
}

function IndexSummary({
  stats,
  error,
}: {
  stats: StatsResponse | null;
  error: string | null;
}) {
  if (error) {
    return <Alert>{error}</Alert>;
  }
  if (!stats) {
    return (
      <p className="text-sm text-mute" role="status">
        Loading repository counts…
      </p>
    );
  }
  const metrics = [
    { label: "Repositories", hint: "Open the list", value: stats.repositories, to: "/repositories" },
    { label: "Files", hint: "Open the list", value: stats.files, to: "/repositories" },
    { label: "Chunks", hint: "Search them", value: stats.chunks, to: "/search" },
    { label: "Embedded", hint: "Search them", value: stats.embedded, to: "/search" },
    { label: "Questions", hint: "Ask another", value: stats.questions, to: "/chat" },
  ] as const;

  return (
    <section className="flex flex-col gap-8">
      <div>
        <h2 className="font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">Index</h2>
        <div className="cm-metrics mt-4 grid grid-cols-2 border-y border-line sm:grid-cols-5">
          {metrics.map((item) => (
            <Link
              key={item.label}
              to={item.to}
              className="group border-line px-3 py-4 hover:bg-panel sm:border-l sm:first:border-l-0"
            >
              <p className="text-xs text-mute">{item.label}</p>
              <p className="mt-1 font-serif text-3xl text-ivory">{item.value}</p>
              <p className="mt-2 text-xs text-mute group-hover:text-copper">{item.hint}</p>
            </Link>
          ))}
        </div>
      </div>
      <div className="flex flex-col gap-4">
        <h2 className="font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">Connected</h2>
        {stats.recent_repositories.length > 0 ? (
          <ul className="cm-list flex flex-col gap-4">
            {stats.recent_repositories.map((repository) => (
              <li key={repository.id}>
                <RepositoryCard repository={repository} />
              </li>
            ))}
          </ul>
        ) : (
          <div className="border border-line bg-panel px-5 py-6">
            <p className="text-sm text-mute">No repositories yet.</p>
            <Link to="/repositories" className={`${primaryButtonClass} mt-4`}>
              Connect a repository
            </Link>
          </div>
        )}
      </div>
    </section>
  );
}

function RepositoryCard({ repository }: { repository: RepositorySummary }) {
  const ready = repository.indexing_status === "ready";
  const commit = repository.commit_hash ? repository.commit_hash.slice(0, 7) : null;
  return (
    <article className="grid gap-5 border border-line bg-panel p-5 sm:grid-cols-[minmax(0,1fr)_148px] sm:items-center">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">{repository.owner}</p>
          <span
            className={`font-mono text-xs uppercase tracking-wider ${ready ? "text-sage" : "text-warn"}`}
          >
            {STATUS_LABEL[repository.indexing_status] ?? repository.indexing_status}
          </span>
        </div>
        <h3 className="mt-2 font-serif text-3xl text-ivory">{repository.name}</h3>
        <p className="mt-2 text-sm text-mute">
          {repository.branch}
          {commit ? ` · ${commit}` : ""}
          {` · ${repository.file_count} files`}
        </p>
        <p className="mt-1 text-sm text-mute">Indexed {formatIndexed(repository.last_indexed_at)}</p>
        <div className="mt-5 flex flex-wrap gap-2">
          <Link to={`/repositories?selected=${repository.id}`} className={primaryButtonClass}>
            Open
          </Link>
          <Link to="/search" className={quietButtonClass}>
            Search
          </Link>
          <Link to="/chat" className={quietButtonClass}>
            Ask
          </Link>
        </div>
      </div>
      <div className="hidden sm:block">
        <AnimationImage scene="explore" size="sm" />
      </div>
    </article>
  );
}

function formatIndexed(value: string | null): string {
  if (!value) {
    return "not yet";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "not yet";
  }
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}
