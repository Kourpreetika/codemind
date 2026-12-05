import type { ReactNode } from "react";

const SCENES = ["hero", "connect", "explore", "search", "ask", "read"] as const;

export type AnimationScene = (typeof SCENES)[number];

export function AnimationImage({ scene, size = "md" }: { scene: AnimationScene; size?: "sm" | "md" }) {
  return (
    <div className={size === "sm" ? "cm-still cm-still-sm" : "cm-still"} aria-hidden="true">
      <svg viewBox="0 0 240 160" className="block h-auto w-full">
        <Window>{pictures[scene]}</Window>
      </svg>
    </div>
  );
}

function Window({ children }: { children: ReactNode }) {
  return (
    <>
      <rect width="240" height="160" fill="#1c1814" />
      <rect x="14" y="16" width="212" height="128" rx="8" fill="#261f19" stroke="#4a4036" />
      <circle cx="30" cy="30" r="3" fill="#e59b90" />
      <circle cx="42" cy="30" r="3" fill="#e8c98a" />
      <circle cx="54" cy="30" r="3" fill="#b4cba8" />
      {children}
    </>
  );
}

function CodeLines() {
  return (
    <>
      <rect x="28" y="50" width="92" height="6" rx="2" fill="#4a4036" />
      <rect x="28" y="66" width="140" height="6" rx="2" fill="#c4b5a6" opacity="0.55" />
      <rect x="28" y="82" width="116" height="6" rx="2" fill="#4a4036" />
      <rect x="28" y="98" width="74" height="6" rx="2" fill="#c4b5a6" opacity="0.4" />
      <rect x="28" y="114" width="128" height="6" rx="2" fill="#4a4036" />
    </>
  );
}

const pictures: Record<AnimationScene, ReactNode> = {
  hero: (
    <>
      <CodeLines />
      <rect className="cm-img-scan" x="24" y="62" width="168" height="14" rx="2" fill="#e4a04a" opacity="0.35" />
      <g className="cm-img-float">
        <rect x="156" y="46" width="52" height="36" rx="6" fill="#171410" stroke="#e4a04a" />
        <rect x="164" y="56" width="28" height="4" rx="1" fill="#f7f2ea" />
        <rect x="164" y="66" width="36" height="4" rx="1" fill="#e4a04a" />
      </g>
    </>
  ),
  connect: (
    <>
      <rect x="28" y="58" width="118" height="28" rx="6" fill="#171410" stroke="#4a4036" />
      <rect x="38" y="69" width="72" height="6" rx="2" fill="#c4b5a6" />
      <g className="cm-img-slide">
        <rect x="150" y="48" width="58" height="72" rx="6" fill="#171410" stroke="#e4a04a" />
        <rect x="160" y="62" width="36" height="5" rx="1" fill="#e4a04a" />
        <rect x="160" y="76" width="28" height="5" rx="1" fill="#4a4036" />
        <rect x="160" y="90" width="32" height="5" rx="1" fill="#4a4036" />
      </g>
    </>
  ),
  explore: (
    <>
      <rect x="28" y="48" width="10" height="78" rx="2" fill="#4a4036" />
      <rect x="46" y="50" width="78" height="8" rx="2" fill="#c4b5a6" opacity="0.7" />
      <rect x="46" y="68" width="96" height="8" rx="2" fill="#4a4036" />
      <rect x="46" y="86" width="64" height="8" rx="2" fill="#4a4036" />
      <rect x="46" y="104" width="88" height="8" rx="2" fill="#4a4036" />
      <rect className="cm-img-scan" x="42" y="46" width="150" height="16" rx="3" fill="#e4a04a" opacity="0.28" />
    </>
  ),
  search: (
    <>
      <CodeLines />
      <g className="cm-img-sweep">
        <circle cx="168" cy="78" r="16" fill="none" stroke="#e4a04a" strokeWidth="3" />
        <line x1="180" y1="90" x2="196" y2="106" stroke="#e4a04a" strokeWidth="3" strokeLinecap="round" />
      </g>
    </>
  ),
  ask: (
    <>
      <rect x="28" y="48" width="120" height="36" rx="8" fill="#171410" stroke="#4a4036" />
      <circle className="cm-img-dot" cx="58" cy="66" r="4" fill="#e4a04a" />
      <circle className="cm-img-dot cm-img-dot-2" cx="78" cy="66" r="4" fill="#e4a04a" />
      <circle className="cm-img-dot cm-img-dot-3" cx="98" cy="66" r="4" fill="#e4a04a" />
      <g className="cm-img-float">
        <rect x="78" y="96" width="132" height="32" rx="8" fill="#171410" stroke="#e4a04a" />
        <rect x="90" y="108" width="72" height="5" rx="1" fill="#f7f2ea" />
      </g>
    </>
  ),
  read: (
    <>
      <CodeLines />
      <rect className="cm-img-scan" x="24" y="78" width="176" height="14" rx="2" fill="#e4a04a" opacity="0.4" />
      <rect x="176" y="48" width="32" height="14" rx="3" fill="#e4a04a" />
      <rect x="182" y="53" width="20" height="4" rx="1" fill="#171410" />
    </>
  ),
};
