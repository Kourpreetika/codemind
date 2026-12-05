import { GitBranch, MessageSquareQuote } from "lucide-react";
import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";

import { AnimationImage } from "../components/AnimationImage";
import { PageHeader } from "../components/PageHeader";

const STEPS = [
  {
    id: "connect",
    label: "Connect",
    title: "Add a repository you want to understand",
    body: "On Repositories, paste a public GitHub link. CodeMind prepares that project so you can explore it, search it, and ask questions about it.",
  },
  {
    id: "explore",
    label: "Explore",
    title: "See the project you connected",
    body: "Once the repository is ready, you can open its files and read the source. The dashboard shows that the project is available.",
  },
  {
    id: "search",
    label: "Search",
    title: "Find a part of the project",
    body: "Search lets you look for a name or describe what you are looking for. The results are places in the project, with the file and the lines.",
  },
  {
    id: "ask",
    label: "Ask",
    title: "Ask a question in your own words",
    body: "Chat answers questions about the connected repository, such as what it does or how one part works. The reply is an explanation of that question.",
  },
  {
    id: "read",
    label: "Read",
    title: "Open the file behind the answer",
    body: "An answer can point to the file it used. Open that file to read the part of the project the answer is about.",
  },
] as const;

const STEP_LINKS: Record<(typeof STEPS)[number]["id"], { to: string; label: string }> = {
  connect: { to: "/repositories", label: "Open Repositories" },
  explore: { to: "/repositories", label: "Open Repositories" },
  search: { to: "/search", label: "Open Search" },
  ask: { to: "/chat", label: "Open Chat" },
  read: { to: "/chat", label: "Open Chat" },
};

type StepId = (typeof STEPS)[number]["id"];

export function AboutPage() {
  const [stepId, setStepId] = useState<StepId>("connect");
  const tabs = useRef<Array<HTMLButtonElement | null>>([]);
  const step = STEPS.find((item) => item.id === stepId) ?? STEPS[0];
  const stepIndex = STEPS.findIndex((item) => item.id === step.id);

  function move(event: KeyboardEvent<HTMLDivElement>, delta: number) {
    event.preventDefault();
    const next = (stepIndex + delta + STEPS.length) % STEPS.length;
    setStepId(STEPS[next].id);
    tabs.current[next]?.focus();
  }

  return (
    <div className="cm-stage mx-auto flex max-w-5xl flex-col gap-10">
      <PageHeader
        kicker="About"
        title="Ask a repository, then see the line"
        lede="CodeMind indexes a public GitHub repository and answers from that source. Every claim you can check points back to a file and a line range."
        action={<AnimationImage scene="hero" />}
      />

      <section aria-label="Who it is for and what you can do" className="grid gap-px bg-line sm:grid-cols-2">
        <IntroItem
          icon={<GitBranch size={18} aria-hidden="true" />}
          title="Who it is for"
          text="Students and developers who need to understand a repository they did not write."
        />
        <IntroItem
          icon={<MessageSquareQuote size={18} aria-hidden="true" />}
          title="What you can do"
          text="Connect a public URL, search symbols, ask a question, and open the cited source."
        />
      </section>

      <section className="flex flex-col gap-5" aria-labelledby="walkthrough-title">
        <div>
          <h2 id="walkthrough-title" className="font-serif text-3xl text-ivory">
            What you can do here
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-mute">
            Choose a part of CodeMind. The note explains what that part is for.
          </p>
        </div>

        <FlowDiagram activeIndex={stepIndex} onSelect={(index) => setStepId(STEPS[index].id)} />

        <div
          role="tablist"
          aria-label="Parts of the application"
          className="flex flex-wrap gap-2"
          onKeyDown={(event) => {
            if (event.key === "ArrowRight" || event.key === "ArrowDown") {
              move(event, 1);
            } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
              move(event, -1);
            } else if (event.key === "Home") {
              event.preventDefault();
              setStepId(STEPS[0].id);
              tabs.current[0]?.focus();
            } else if (event.key === "End") {
              event.preventDefault();
              setStepId(STEPS[STEPS.length - 1].id);
              tabs.current[STEPS.length - 1]?.focus();
            }
          }}
        >
          {STEPS.map((item, index) => {
            const selected = item.id === step.id;
            return (
              <button
                key={item.id}
                ref={(node) => {
                  tabs.current[index] = node;
                }}
                id={`step-tab-${item.id}`}
                type="button"
                role="tab"
                aria-selected={selected}
                aria-controls="step-panel"
                tabIndex={selected ? 0 : -1}
                onClick={() => setStepId(item.id)}
                className={
                  selected
                    ? "min-h-11 border border-copper bg-panel px-3 text-sm text-ivory"
                    : "min-h-11 border border-line px-3 text-sm text-mute hover:border-copper hover:text-ivory"
                }
              >
                <span className="font-mono text-copper">{index + 1}</span> {item.label}
              </button>
            );
          })}
        </div>

        <div key={step.id} className="cm-swap grid items-start gap-6 sm:grid-cols-[minmax(0,1fr)_220px]">
          <div id="step-panel" role="tabpanel" aria-labelledby={`step-tab-${step.id}`} className="border-l-2 border-copper pl-4">
            <h3 className="font-serif text-2xl text-ivory">{step.title}</h3>
            <p className="mt-2 max-w-2xl text-sm leading-7 text-mute">{step.body}</p>
            <Link
              to={STEP_LINKS[step.id].to}
              className="mt-4 inline-flex min-h-11 items-center text-sm text-ivory underline decoration-copper underline-offset-4 hover:text-copper"
            >
              {STEP_LINKS[step.id].label}
            </Link>
          </div>
          <AnimationImage scene={step.id} />
        </div>
      </section>

      <p className="text-sm text-mute">
        Ready to try it?{" "}
        <Link to="/repositories" className="text-ivory underline decoration-copper underline-offset-4 hover:text-copper">
          Connect a repository
        </Link>{" "}
        or{" "}
        <Link to="/chat" className="text-ivory underline decoration-copper underline-offset-4 hover:text-copper">
          open Chat
        </Link>
        .
      </p>
    </div>
  );
}

function IntroItem({ icon, title, text }: { icon: ReactNode; title: string; text: string }) {
  return (
    <article className="cm-card bg-panel px-5 py-6">
      <div className="text-copper">{icon}</div>
      <h2 className="mt-3 font-serif text-xl text-ivory">{title}</h2>
      <p className="mt-2 text-sm leading-6 text-mute">{text}</p>
    </article>
  );
}

function FlowDiagram({ activeIndex, onSelect }: { activeIndex: number; onSelect: (index: number) => void }) {
  const labels = STEPS.map((item) => item.label);
  return (
    <figure>
      <svg
        viewBox="0 0 640 148"
        role="img"
        aria-labelledby="flow-title flow-desc"
        className="h-auto w-full"
      >
        <title id="flow-title">Five parts of CodeMind</title>
        <desc id="flow-desc">
          Connect a repository, explore it, search it, ask a question, and read the file behind the answer. Part{" "}
          {activeIndex + 1}, {labels[activeIndex]}, is highlighted.
        </desc>
        <line className="cm-flow-line" x1="48" y1="58" x2="592" y2="58" stroke="#e4a04a" strokeWidth="2" />
        <circle className="cm-traveler" r="4.5" cy="58" fill="#f7f2ea">
          <animate attributeName="cx" values="48;592;48" dur="9s" repeatCount="indefinite" />
        </circle>
        {labels.map((label, index) => {
          const x = 48 + index * 136;
          const active = index === activeIndex;
          return (
            <g key={label} className="cursor-pointer" onClick={() => onSelect(index)}>
              {active ? (
                <circle className="cm-node-ring" cx={x} cy="58" r="16" fill="none" stroke="#e4a04a" strokeWidth="2" />
              ) : null}
              <circle cx={x} cy="58" r={active ? 16 : 11} fill={active ? "#e4a04a" : "#261f19"} stroke="#e4a04a" strokeWidth="2" />
              <text
                x={x}
                y="64"
                textAnchor="middle"
                fill={active ? "#171410" : "#f7f2ea"}
                fontFamily="IBM Plex Mono, ui-monospace, monospace"
                fontSize="12"
              >
                {index + 1}
              </text>
              <text
                x={x}
                y="104"
                textAnchor="middle"
                fill={active ? "#e4a04a" : "#c4b5a6"}
                fontFamily="Figtree, ui-sans-serif, sans-serif"
                fontSize="14"
              >
                {label}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
