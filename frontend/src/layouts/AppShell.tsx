import { BookOpen, FolderGit2, LayoutDashboard, MessagesSquare, Search } from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

const links = [
  { to: "/about", label: "About", end: false, icon: BookOpen },
  { to: "/dashboard", label: "Dashboard", end: false, icon: LayoutDashboard },
  { to: "/repositories", label: "Repositories", end: false, icon: FolderGit2 },
  { to: "/search", label: "Search", end: false, icon: Search },
  { to: "/chat", label: "Chat", end: false, icon: MessagesSquare },
];

export function AppShell() {
  const location = useLocation();
  return (
    <div className="min-h-screen bg-ink text-ivory md:grid md:grid-cols-[15.5rem_minmax(0,1fr)]">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-20 focus:bg-ivory focus:px-3 focus:py-2 focus:text-sm focus:text-ink"
      >
        Skip to content
      </a>
      <aside className="border-b border-line bg-rail md:min-h-screen md:border-b-0 md:border-r">
        <NavLink to="/about" className="block px-5 py-7 hover:text-copper">
          <p className="font-serif text-[1.85rem] leading-none">CodeMind</p>
          <p className="mt-3 font-mono text-[0.62rem] uppercase tracking-[0.24em] text-copper">Source, cited</p>
        </NavLink>
        <nav className="flex flex-wrap px-2 pb-3 md:block md:px-3 md:pb-8" aria-label="Primary">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.end}
              className={({ isActive }) => navClass(isActive)}
            >
              <link.icon size={16} aria-hidden="true" />
              {link.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main id="main" className="min-w-0 px-4 py-8 sm:px-6 md:px-10 md:py-10">
        <div key={location.pathname} className="cm-page">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

function navClass(isActive: boolean): string {
  return [
    "flex min-h-11 items-center gap-2 border-b-2 px-3 py-2 text-sm md:border-b-0 md:border-l-2",
    isActive ? "border-copper bg-panel font-medium text-ivory" : "border-transparent text-mute hover:bg-panel hover:text-ivory",
  ].join(" ");
}
