import type { ReactNode } from "react";

export function PageHeader({
  kicker,
  title,
  lede,
  action,
}: {
  kicker?: string;
  title: string;
  lede: ReactNode;
  action?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-6">
      <div className="max-w-2xl">
        {kicker ? (
          <p className="font-mono text-[0.68rem] uppercase tracking-[0.2em] text-copper">{kicker}</p>
        ) : null}
        <h1 className={`${kicker ? "mt-2" : ""} font-serif text-[2.65rem] font-medium leading-[1.05] text-ivory`}>
          {title}
        </h1>
        <p className="mt-3 max-w-xl text-[1.02rem] leading-7 text-mute">{lede}</p>
        <div className="cm-rule max-w-xs" aria-hidden="true" />
      </div>
      {action}
    </header>
  );
}
