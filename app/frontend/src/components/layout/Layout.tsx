import { useState, useEffect } from 'react';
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
  { id: 'cleanup', label: 'Nettoyage', icon: '🧹' },
  { id: 'evolution', label: 'Évolution', icon: '📈' },
  { id: 'config', label: 'Scan & Import', icon: '⚙️' },
];

export const Layout = ({ children, currentTab, setCurrentTab }: { 
  children: React.ReactNode,
  currentTab: string,
  setCurrentTab: (id: string) => void
}) => {
  const [theme, setTheme] = useState(() => {
    return localStorage.getItem('app-theme') || 'standard';
  });
  const [showTransition, setShowTransition] = useState(false);
  const [particles, setParticles] = useState<any[]>([]);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'clothilde') {
      root.classList.add('theme-clothilde');
    } else {
      root.classList.remove('theme-clothilde');
    }
    localStorage.setItem('app-theme', theme);
  }, [theme]);

  return (
    <div className="max-w-[1400px] mx-auto px-6 relative z-10">
      <header className="py-6 pb-5 border-b border-border flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3 shrink-0">
          <div className="flex items-center gap-2 bg-surface/20 p-1 px-2 rounded-lg border border-border2/30">
            <img src="/logo_marine_national.png" alt="Marine Nationale" className="h-8 md:h-9 w-auto object-contain" />
            <img src="/logo_CENTEX.png" alt="CENTEX" className="h-8 md:h-9 w-auto object-contain" />
          </div>
          <div className="h-7 w-[1px] bg-border mx-0.5" />
          <div>
            <h1 className="text-lg md:text-xl font-bold tracking-tight m-0 leading-tight">Catalogue de Fichiers</h1>
            <span className="text-[10px] md:text-xs text-text3 font-medium">Data Explorer</span>
          </div>
        </div>

        {/* Center: PATSIMAR image banner */}
        <div className="hidden md:flex justify-center items-center flex-1 max-w-xs lg:max-w-md">
          <img 
            src="/centex_patsimar.jpg" 
            alt="PatSimar" 
            className="h-10 w-auto object-contain rounded border border-border/30 opacity-90 hover:opacity-100 transition-all duration-300" 
          />
        </div>
        
        <div className="flex items-center gap-4 shrink-0">
          <button 
            onClick={() => {
              if (theme === 'standard') {
                // Generate 50 flower particles with random propulsion angles
                const emojis = ['🌸', '🌺', '💮', '🏵️', '🌼'];
                const list = [];
                for (let i = 0; i < 50; i++) {
                  const angle = Math.random() * Math.PI * 2;
                  const distance = 120 + Math.random() * 320;
                  list.push({
                    id: i,
                    emoji: emojis[Math.floor(Math.random() * emojis.length)],
                    dx: Math.cos(angle) * distance,
                    dy: Math.sin(angle) * distance,
                    rot: 180 + Math.random() * 540,
                    scale: 0.6 + Math.random() * 0.9,
                    delay: Math.random() * 3.2
                  });
                }
                setParticles(list);
                setTheme('clothilde');
                setShowTransition(true);
                setTimeout(() => {
                  setShowTransition(false);
                }, 5000);
              } else {
                setTheme('standard');
              }
            }}
            className="flex items-center gap-1.5 py-1.5 px-3 bg-surface border border-border2 hover:border-accent rounded-full text-xs font-semibold text-text2 hover:text-accent transition-all cursor-pointer shadow-custom"
            title="Changer de thème"
          >
            {theme === 'clothilde' ? '⚙️ Mode Standard' : '🌸 Mode Clothilde'}
          </button>
          
          <div className="flex items-center gap-2 text-xs text-text3">
            <div className="w-2 h-2 rounded-full bg-success shadow-[0_0_8px_var(--color-success)] animate-[pulse_2s_infinite]" />
            <span>PostgreSQL connecté</span>
          </div>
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

      {/* Flower Explosion Transition Overlay */}
      {showTransition && (
        <div className="fixed inset-0 z-[99999] bg-[#0f050e]/95 backdrop-blur-md flex flex-col items-center justify-center overflow-hidden animate-in fade-in duration-500">
          {/* Particle Fireworks Container */}
          <div className="absolute inset-0 pointer-events-none overflow-hidden">
            {particles.map(p => (
              <span 
                key={p.id} 
                className="absolute text-3xl select-none animate-flower-burst"
                style={{
                  left: '50%',
                  top: '50%',
                  animationDelay: `${p.delay}s`,
                  '--dx': `${p.dx}px`,
                  '--dy': `${p.dy}px`,
                  '--rot': `${p.rot}deg`,
                  '--scale': p.scale,
                } as React.CSSProperties}
              >
                {p.emoji}
              </span>
            ))}
          </div>

          {/* Central Spinning Flower */}
          <div className="relative flex flex-col items-center gap-5 z-10">
            <div className="w-28 h-28 flex items-center justify-center text-7xl animate-[spin_3s_linear_infinite] filter drop-shadow-[0_0_15px_rgba(244,114,182,0.6)] select-none">
              🌸
            </div>
            <div className="text-pink-300 font-bold tracking-[0.25em] text-xs uppercase animate-pulse font-jetbrains">
              Transformation Clothilde...
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
