import { useState, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchEvolution, fetchAgeDistribution } from '../../../api/evolution';
import { Spinner } from '../../ui/Spinner';
import { 
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, 
  ResponsiveContainer, AreaChart, Area 
} from 'recharts';
import { cn } from '../../ui/Card';

const SIZE_RANGES = ["< 1Mo", "1Mo - 100Mo", "100Mo - 1Go", "> 1Go"];
const COLORS = ['#6c8fff', '#a78bfa', '#34d399', '#fbbf24', '#f87171', '#60bff8', '#f472b6', '#e879f9'];

const fmtSize = (n?: number) => {
  if (!n) return '0 o';
  if (n >= 1e12) return (n / 1e12).toFixed(2) + ' To';
  if (n >= 1e9) return (n / 1e9).toFixed(2) + ' Go';
  if (n >= 1e6) return (n / 1e6).toFixed(1) + ' Mo';
  if (n >= 1e3) return (n / 1e3).toFixed(0) + ' Ko';
  return n + ' o';
};

const fmtDate = (d?: string) => {
  if (!d) return '—';
  return new Date(d).toLocaleDateString('fr-FR', { day: '2-digit', month: 'short', year: 'numeric' });
};

export const EvolutionTab = () => {
  const [viewMode, setViewMode] = useState<'indexation' | 'modification' | 'creation'>('indexation');
  const [metric, setMetric] = useState<'count' | 'size'>('count');
  const [dimension, setDimension] = useState<'global' | 'extension' | 'source' | 'size_range'>('global');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  
  const [selectedExts, setSelectedExts] = useState<string[]>([]);
  const [selectedRanges, setSelectedRanges] = useState<string[]>(SIZE_RANGES);
  
  // 1. Charger les snapshots d'évolution d'index (depuis la base)
  const { data: snapshots, isLoading: isSnapLoading, isError: isSnapError } = useQuery({
    queryKey: ['evolution'],
    queryFn: fetchEvolution,
    enabled: viewMode === 'indexation',
  });

  // 2. Charger les distributions d'âges (depuis la base)
  const { data: ageData, isLoading: isAgeLoading, isError: isAgeError } = useQuery({
    queryKey: ['ageDistribution'],
    queryFn: fetchAgeDistribution,
    enabled: viewMode !== 'indexation',
  });

  // Extraire toutes les extensions des snapshots pour le filtre
  const allExts = useMemo(() => {
    if (!snapshots) return [];
    const set = new Set<string>();
    snapshots.forEach(s => Object.keys(s.by_extension || {}).forEach(e => set.add(e)));
    const sorted = Array.from(set).sort();
    if (selectedExts.length === 0) setSelectedExts(sorted.slice(0, 5)); // top 5 par défaut
    return sorted;
  }, [snapshots, selectedExts.length]);

  // Filtrer les snapshots par date
  const filteredSnapshots = useMemo(() => {
    if (!snapshots) return [];
    return snapshots.filter(s => {
      if (dateFrom && s.timestamp < dateFrom) return false;
      if (dateTo && s.timestamp > dateTo + 'T23:59:59') return false;
      return true;
    });
  }, [snapshots, dateFrom, dateTo]);

  // Préparer les données pour le graphique historique d'indexation
  const chartData = useMemo(() => {
    return filteredSnapshots.map(s => {
      const point: any = { date: fmtDate(s.timestamp), rawTimestamp: s.timestamp };
      if (dimension === 'global') {
        point['Global'] = metric === 'count' ? s.total_files : s.total_size_bytes;
      } else if (dimension === 'extension') {
        selectedExts.forEach(ext => {
          const bucket = s.by_extension?.[ext];
          point[ext] = bucket ? (metric === 'count' ? bucket.count : bucket.size) : 0;
        });
      } else if (dimension === 'source') {
        Object.keys(s.by_source || {}).forEach(src => {
          const bucket = s.by_source[src];
          point[src] = bucket ? (metric === 'count' ? bucket.count : bucket.size) : 0;
        });
      } else if (dimension === 'size_range') {
        selectedRanges.forEach(range => {
          const bucket = s.by_size_range?.[range];
          point[range] = bucket ? (metric === 'count' ? bucket.count : bucket.size) : 0;
        });
      }
      return point;
    });
  }, [filteredSnapshots, dimension, metric, selectedExts, selectedRanges]);

  const lines = useMemo(() => {
    if (chartData.length === 0) return [];
    return Object.keys(chartData[0]).filter(k => k !== 'date' && k !== 'rawTimestamp');
  }, [chartData]);

  // Préparer les données pour les distributions d'âges (création/modification)
  const ageChartData = useMemo(() => {
    if (!ageData) return [];
    const sourceList = viewMode === 'modification' ? ageData.modifications : ageData.creations;
    
    // Filtrer par date si spécifié
    return sourceList
      .filter(pt => {
        if (dateFrom && pt.date < dateFrom.substring(0, 7)) return false;
        if (dateTo && pt.date > dateTo.substring(0, 7)) return false;
        return true;
      })
      .map(pt => ({
        date: pt.date,
        "Volume": metric === 'count' ? pt.count : pt.size
      }));
  }, [ageData, viewMode, metric, dateFrom, dateTo]);

  // Déterminer la couleur thématique selon le mode actif
  const modeColor = viewMode === 'indexation' 
    ? '#6c8fff' 
    : viewMode === 'modification' ? '#a78bfa' : '#34d399';

  const isLoading = viewMode === 'indexation' ? isSnapLoading : isAgeLoading;
  const isError = viewMode === 'indexation' ? isSnapError : isAgeError;

  if (isLoading) return <div className="p-16 text-center"><Spinner className="w-8 h-8" /></div>;
  if (isError) return <div className="p-16 text-center text-danger">Erreur de connexion au serveur BDD.</div>;

  return (
    <div className="animate-in fade-in duration-500">
      
      {/* 1. Sélecteur de Mode */}
      <div className="flex gap-2 mb-6">
        <button
          onClick={() => setViewMode('indexation')}
          className={cn(
            "px-4 py-2.5 text-xs font-bold uppercase tracking-wider rounded-lg border transition-all duration-200",
            viewMode === 'indexation' 
              ? "bg-accent/15 border-accent text-accent shadow-sm" 
              : "bg-surface border-border text-text3 hover:text-text"
          )}
        >
          📊 Historique de l'Index (Scans)
        </button>
        <button
          onClick={() => setViewMode('modification')}
          className={cn(
            "px-4 py-2.5 text-xs font-bold uppercase tracking-wider rounded-lg border transition-all duration-200",
            viewMode === 'modification' 
              ? "bg-accent2/15 border-accent2 text-accent2 shadow-sm" 
              : "bg-surface border-border text-text3 hover:text-text"
          )}
        >
          🕰️ Âge par Date de Modification
        </button>
        <button
          onClick={() => setViewMode('creation')}
          className={cn(
            "px-4 py-2.5 text-xs font-bold uppercase tracking-wider rounded-lg border transition-all duration-200",
            viewMode === 'creation' 
              ? "bg-success/15 border-success text-success shadow-sm" 
              : "bg-surface border-border text-text3 hover:text-text"
          )}
        >
          🆕 Âge par Date de Création
        </button>
      </div>

      {/* 2. Barre d'outils de filtres */}
      <div className="flex flex-wrap items-center gap-3 mb-6 p-4 bg-surface border border-border rounded-xl">
        <select 
          value={metric} 
          onChange={e => setMetric(e.target.value as 'count'|'size')} 
          className="px-3 py-2 bg-bg3 border border-border2 rounded text-sm text-text outline-none focus:border-accent"
        >
          <option value="count">Nombre de fichiers</option>
          <option value="size">Taille totale</option>
        </select>
        
        {viewMode === 'indexation' && (
          <>
            <span className="text-text3 text-sm px-1">par</span>
            <select 
              value={dimension} 
              onChange={e => setDimension(e.target.value as any)} 
              className="px-3 py-2 bg-bg3 border border-border2 rounded text-sm text-text outline-none focus:border-accent"
            >
              <option value="global">Global</option>
              <option value="extension">Extension</option>
              <option value="source">Source NAS</option>
              <option value="size_range">Tranche de taille</option>
            </select>
          </>
        )}

        <div className="flex-1" />

        <div className="flex items-center gap-2">
          <input 
            type="date" 
            value={dateFrom} 
            onChange={e => setDateFrom(e.target.value)} 
            className="px-2 py-1.5 bg-bg3 border border-border2 rounded text-sm text-text custom-date-input" 
          />
          <span className="text-text3 text-sm">à</span>
          <input 
            type="date" 
            value={dateTo} 
            onChange={e => setDateTo(e.target.value)} 
            className="px-2 py-1.5 bg-bg3 border border-border2 rounded text-sm text-text custom-date-input" 
          />
        </div>
      </div>

      {/* 3. Filtres spécifiques du mode Indexation */}
      {viewMode === 'indexation' && dimension === 'extension' && (
        <div className="mb-6 p-4 bg-surface border border-border rounded-xl">
          <div className="text-sm font-semibold mb-2">Sélectionnez les extensions (max recommandé 10) :</div>
          <div className="flex flex-wrap gap-2 max-h-[140px] overflow-y-auto pr-2">
            {allExts.map(ext => (
              <label key={ext} className="flex items-center gap-1.5 text-sm cursor-pointer hover:text-accent">
                <input 
                  type="checkbox" 
                  checked={selectedExts.includes(ext)}
                  onChange={e => {
                    if (e.target.checked) setSelectedExts([...selectedExts, ext]);
                    else setSelectedExts(selectedExts.filter(x => x !== ext));
                  }} 
                  className="accent-accent"
                />
                .{ext}
              </label>
            ))}
          </div>
        </div>
      )}

      {viewMode === 'indexation' && dimension === 'size_range' && (
        <div className="mb-6 p-4 bg-surface border border-border rounded-xl">
          <div className="flex flex-wrap gap-4">
            {SIZE_RANGES.map(r => (
              <label key={r} className="flex items-center gap-1.5 text-sm cursor-pointer hover:text-accent">
                <input 
                  type="checkbox" 
                  checked={selectedRanges.includes(r)}
                  onChange={e => {
                    if (e.target.checked) setSelectedRanges([...selectedRanges, r]);
                    else setSelectedRanges(selectedRanges.filter(x => x !== r));
                  }} 
                  className="accent-accent"
                />
                {r}
              </label>
            ))}
          </div>
        </div>
      )}

      {/* 4. Graphiques */}
      <div className="h-[400px] w-full bg-surface border border-border rounded-xl p-4 mb-6 pt-6 relative overflow-hidden">
        {viewMode === 'indexation' ? (
          // Graphique historique des scans
          snapshots && snapshots.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 12 }} tickLine={false} />
                <YAxis 
                  stroke="#64748b" 
                  tick={{ fill: '#64748b', fontSize: 12 }} 
                  tickLine={false} 
                  tickFormatter={val => metric === 'size' ? fmtSize(val) : val.toLocaleString('fr-FR')} 
                  width={80} 
                />
                <Tooltip 
                  contentStyle={{ backgroundColor: 'var(--bg2)', borderColor: 'var(--border2)', borderRadius: '8px' }}
                  itemStyle={{ color: 'var(--text)' }}
                  formatter={(value: number) => metric === 'size' ? fmtSize(value) : value.toLocaleString('fr-FR')}
                />
                <Legend wrapperStyle={{ paddingTop: '20px' }} />
                {lines.map((line, i) => (
                  <Line 
                    key={line} 
                    type="monotone" 
                    dataKey={line} 
                    stroke={COLORS[i % COLORS.length]} 
                    strokeWidth={2}
                    dot={{ r: 4, fill: 'var(--bg)', strokeWidth: 2 }}
                    activeDot={{ r: 6 }}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-full flex flex-col justify-center items-center text-text3">
              <span className="text-4xl mb-2">📊</span>
              <span>Aucun snapshot d'évolution enregistré. Effectuez un scan pour commencer.</span>
            </div>
          )
        ) : (
          // Graphique d'aire pour les distributions d'âges (créations/modifications)
          ageChartData.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={ageChartData}>
                <defs>
                  <linearGradient id="colorAge" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={modeColor} stopOpacity={0.4}/>
                    <stop offset="95%" stopColor={modeColor} stopOpacity={0.0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 11 }} tickLine={false} />
                <YAxis 
                  stroke="#64748b" 
                  tick={{ fill: '#64748b', fontSize: 12 }} 
                  tickLine={false} 
                  tickFormatter={val => metric === 'size' ? fmtSize(val) : val.toLocaleString('fr-FR')} 
                  width={80} 
                />
                <Tooltip 
                  contentStyle={{ backgroundColor: 'var(--bg2)', borderColor: 'var(--border2)', borderRadius: '8px' }}
                  itemStyle={{ color: 'var(--text)' }}
                  formatter={(value: number) => metric === 'size' ? fmtSize(value) : value.toLocaleString('fr-FR')}
                />
                <Area 
                  type="monotone" 
                  dataKey="Volume" 
                  stroke={modeColor} 
                  fillOpacity={1} 
                  fill="url(#colorAge)" 
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-full flex flex-col justify-center items-center text-text3">
              <span className="text-4xl mb-2">🕰️</span>
              <span>Aucune donnée temporelle trouvée pour cette période.</span>
            </div>
          )
        )}
      </div>

      {/* 5. Tableaux de Données */}
      {viewMode === 'indexation' ? (
        chartData.length > 0 && (
          <div className="overflow-x-auto rounded-[12px] border border-border">
            <table className="w-full border-collapse text-[0.85rem] text-left">
              <thead>
                <tr>
                  <th className="p-3 font-semibold text-text3 bg-bg3 border-b border-border">Date du Scan</th>
                  {lines.map((l) => (
                    <th key={l} className="p-3 font-semibold text-text3 bg-bg3 border-b border-border">{l}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {chartData.map((row, i) => (
                  <tr key={row.date} className="border-b border-border hover:bg-surface">
                    <td className="p-3 text-text3">{row.date}</td>
                    {lines.map(l => {
                      const val = row[l];
                      const prevVal = i > 0 ? chartData[i-1][l] : null;
                      let deltaHtml = null;
                      if (prevVal !== null && prevVal !== 0) {
                        const diff = val - prevVal;
                        const pct = ((diff / prevVal) * 100).toFixed(1);
                        const isPos = diff > 0;
                        deltaHtml = (
                          <span className={cn("text-[0.72rem] ml-1.5", isPos ? "text-danger" : "text-success")}>
                            {isPos ? '+' : ''}{pct}%
                          </span>
                        );
                      }
                      return (
                        <td key={l} className="p-3 whitespace-nowrap">
                          <span className="font-medium text-text">{metric === 'size' ? fmtSize(val) : val?.toLocaleString('fr-FR')}</span>
                          {deltaHtml}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : (
        ageChartData.length > 0 && (
          <div className="overflow-x-auto rounded-[12px] border border-border max-w-[600px]">
            <table className="w-full border-collapse text-[0.85rem] text-left">
              <thead>
                <tr>
                  <th className="p-3 font-semibold text-text3 bg-bg3 border-b border-border">Mois (AAAA-MM)</th>
                  <th className="p-3 font-semibold text-text3 bg-bg3 border-b border-border">
                    {metric === 'size' ? 'Taille accumulée' : 'Nombre de fichiers'}
                  </th>
                </tr>
              </thead>
              <tbody>
                {ageChartData.map((row) => (
                  <tr key={row.date} className="border-b border-border hover:bg-surface">
                    <td className="p-3 text-text2 font-mono">{row.date}</td>
                    <td className="p-3 whitespace-nowrap font-bold text-text">
                      {metric === 'size' ? fmtSize(row.Volume) : row.Volume.toLocaleString('fr-FR')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}
    </div>
  );
};
