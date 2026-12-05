import { BookOpen, FolderGit2, LayoutDashboard, MessagesSquare, Search, Square, Volume2 } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

import { MotionField } from "../components/MotionField";
import { setSoundOn, soundIsOn, startBackgroundSound } from "../sound";

const links = [
  { to: "/about", label: "About", end: false, icon: BookOpen },
  { to: "/dashboard", label: "Dashboard", end: false, icon: LayoutDashboard },
  { to: "/repositories", label: "Repositories", end: false, icon: FolderGit2 },
  { to: "/search", label: "Search", end: false, icon: Search },
  { to: "/chat", label: "Chat", end: false, icon: MessagesSquare },
];

export function AppShell() {
  const location = useLocation();
  const [soundOn, setSoundOnState] = useState(soundIsOn);

  useEffect(() => {
    if (!soundOn) {
      return;
    }
    const start = () => {
      void startBackgroundSound();
      window.removeEventListener("pointerdown", start);
    };
    window.addEventListener("pointerdown", start);
    return () => window.removeEventListener("pointerdown", start);
  }, [soundOn]);

  return (
    <div className="relative min-h-screen bg-ink text-ivory md:grid md:grid-cols-[15.5rem_minmax(0,1fr)]">
      <MotionField />
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-20 focus:bg-ivory focus:px-3 focus:py-2 focus:text-sm focus:text-ink"
      >
        Skip to content
      </a>
      <aside className="relative z-10 flex flex-col border-b border-line bg-rail md:min-h-screen md:border-b-0 md:border-r">
        <NavLink to="/about" className="block px-5 py-7 hover:text-copper">
          <p className="font-serif text-[1.85rem] leading-none">CodeMind</p>
          <p className="mt-3 font-mono text-[0.62rem] uppercase tracking-[0.24em] text-copper">Source, cited</p>
          <div className="mt-4 h-0.5 overflow-hidden" aria-hidden="true">
            <div className="cm-scan" />
          </div>
        </NavLink>
        <div className="mx-auto hidden py-6 md:block" aria-hidden="true">
          <svg width="36" height="36" viewBox="0 0 36 36">
            <circle className="cm-orbit" cx="18" cy="18" r="14" fill="none" stroke="#e4a04a" strokeWidth="1.25" strokeDasharray="10 8" />
            <circle className="cm-orbit-reverse" cx="18" cy="18" r="8" fill="none" stroke="#c4b5a6" strokeWidth="1.25" strokeDasharray="4 6" />
          </svg>
        </div>
        <nav className="flex flex-wrap px-2 pb-3 md:block md:px-3 md:pb-8" aria-label="Primary">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.end}
              className={({ isActive }) => navClass(isActive)}
            >
              <link.icon size={16} aria-hidden="true" className="transition-transform group-hover:translate-x-0.5" />
              {link.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <button
        type="button"
        aria-pressed={soundOn}
        onClick={() => {
          const next = !soundOn;
          setSoundOnState(next);
          setSoundOn(next);
        }}
        className="fixed bottom-4 right-4 z-30 inline-flex min-h-11 items-center gap-2 border border-line bg-panel px-4 text-sm text-ivory shadow-lg hover:border-copper"
      >
        {soundOn ? <Square size={14} aria-hidden="true" /> : <Volume2 size={16} aria-hidden="true" />}
        {soundOn ? "Stop music" : "Play music"}
      </button>
      <main id="main" className="relative z-10 min-w-0 px-4 pb-24 pt-8 sm:px-6 md:px-10 md:pb-28 md:pt-10">
        <div key={location.pathname} className="cm-page">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

function navClass(isActive: boolean): string {
  return [
    "group flex min-h-11 items-center gap-2 border-b-2 px-3 py-2 text-sm md:border-b-0 md:border-l-2",
    isActive ? "border-copper bg-panel font-medium text-ivory" : "border-transparent text-mute hover:bg-panel hover:text-ivory",
  ].join(" ");
}
