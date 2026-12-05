import type { ReactNode } from "react";

export function Alert({
  children,
  tone = "error",
}: {
  children: ReactNode;
  tone?: "error" | "warn" | "status";
}) {
  const toneClass =
    tone === "warn"
      ? "border-warn/50 text-warn"
      : tone === "status"
        ? "border-line text-mute"
        : "border-clay/60 text-clay";
  return (
    <p className={`border-l-2 px-4 py-3 text-sm leading-6 ${toneClass}`} role={tone === "status" ? "status" : "alert"}>
      {children}
    </p>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <p className="border border-dashed border-line px-4 py-8 text-sm leading-6 text-mute">{children}</p>
  );
}
