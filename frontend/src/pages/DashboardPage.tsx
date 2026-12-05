import { RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";

import { Alert } from "../components/Alert";
import { PageHeader } from "../components/PageHeader";
import { useHealth } from "../hooks/useHealth";
import { useStats } from "../hooks/useStats";
import { quietButtonClass } from "../ui";
import { STATUS_LABEL, type StatsResponse } from "../types/repository";

export function DashboardPage() {
  const { health, error, loading, refresh } = useHealth();
  const statsState = useStats();
  const ready = health?.status === "ok";

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-8">
      <PageHeader
        title="Dashboard"
        lede="Live counts for the indexed repositories."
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
              ? "The index is connected."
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
    { label: "Repositories", value: stats.repositories, to: "/repositories" },
    { label: "Files", value: stats.files, to: "/repositories" },
    { label: "Chunks", value: stats.chunks, to: "/search" },
    { label: "Embedded", value: stats.embedded, to: "/search" },
    { label: "Questions", value: stats.questions, to: "/chat" },
  ] as const;

  return (
    <section className="flex flex-col gap-6">
      <h2 className="font-mono text-[0.68rem] uppercase tracking-[0.18em] text-copper">Index</h2>
      <div className="grid grid-cols-2 border-y border-line sm:grid-cols-5">
        {metrics.map((item) => (
          <Link
            key={item.label}
            to={item.to}
            className="border-line px-3 py-4 hover:bg-panel sm:border-l sm:first:border-l-0"
          >
            <p className="text-xs text-mute">{item.label}</p>
            <p className="mt-1 font-serif text-3xl text-ivory">{item.value}</p>
          </Link>
        ))}
      </div>
      {stats.recent_repositories.length > 0 ? (
        <ul className="border-t border-line">
          {stats.recent_repositories.map((repository) => (
            <li key={repository.id} className="border-b border-line">
              <Link
                to={`/repositories?selected=${repository.id}`}
                className="flex min-h-12 items-center justify-between gap-3 px-2 py-3 text-sm hover:bg-panel hover:text-copper"
              >
                <span>
                  {repository.owner}/{repository.name}
                </span>
                <span
                  className={`font-mono text-xs uppercase tracking-wider ${
                    repository.indexing_status === "ready" ? "text-sage" : "text-warn"
                  }`}
                >
                  {STATUS_LABEL[repository.indexing_status] ?? repository.indexing_status}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-mute">No repositories yet. Connect one from Repositories.</p>
      )}
    </section>
  );
}
