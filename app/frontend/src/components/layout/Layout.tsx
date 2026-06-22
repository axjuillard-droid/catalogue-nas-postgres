import { cn } from '../ui/Card';

type Tab = {
  id: string;
  label: string;
  icon: string;
};

const TABS: Tab[] = [
  { id: 'dashboard', label: 'Dashboard', icon: '📊' },
  { id: 'search', label: 'Recherche', icon: '🔍' },
  { id: 'heaviest', label: 'Fichiers lourds', icon: '⚖️' },
  { id: 'evolution', label: 'Évolution', icon: '📈' },
  { id: 'config', label: 'Scan & Import', icon: '⚙️' },
];

export const Layout = ({ children, currentTab, setCurrentTab }: { 
  children: React.ReactNode,
  currentTab: string,
  setCurrentTab: (id: string) => void
}) => {
  return (
    <div className="max-w-[1400px] mx-auto px-6 relative z-10">
      <header className="py-6 pb-5 border-b border-border flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <div className="w-[42px] h-[42px] bg-gradient-to-br from-accent to-accent2 rounded-[10px] flex items-center justify-center text-xl shadow-[0_4px_16px_rgba(108,143,255,0.3)]">
            🗂️
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight m-0">Catalogue de Fichiers</h1>
            <span className="text-xs text-text3">Data Explorer</span>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs text-text3">
          <div className="w-2 h-2 rounded-full bg-success shadow-[0_0_8px_theme('colors.success')] animate-[pulse_2s_infinite]" />
          <span>PostgreSQL connecté</span>
        </div>
      </header>
      
      <nav className="flex gap-1 pt-5 flex-wrap">
        {TABS.map(tab => (
          <button
            key={tab.id}
            onClick={() => setCurrentTab(tab.id)}
            className={cn(
              "px-[18px] py-2 rounded-lg border border-transparent bg-transparent text-text2 text-sm font-medium transition-all duration-200",
              "hover:bg-surface hover:text-text",
              currentTab === tab.id && "bg-gradient-to-br from-[rgba(108,143,255,0.2)] to-[rgba(167,139,250,0.12)] border-[rgba(108,143,255,0.35)] text-accent hover:bg-gradient-to-br hover:text-accent font-bold"
            )}
          >
            {tab.icon} {tab.label}
          </button>
        ))}
      </nav>

      <main className="py-7">
        {children}
      </main>
    </div>
  );
};
