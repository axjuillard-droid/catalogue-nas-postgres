import { useState, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchEvolution } from '../../../api/evolution';
import { Spinner } from '../../ui/Spinner';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { cn } from '../../ui/Card';

const SIZE_RANGES = ["< 1Mo", "1Mo - 100Mo", "100Mo - 1Go", "> 1Go"];
const COLORS = ['#6c8fff','#a78bfa','#34d399','#fbbf24','#f87171','#60bff8','#f472b6','#e879f9'];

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
  const [metric, setMetric] = useState<'count' | 'size'>('count');
  const [dimension, setDimension] = useState<'global' | 'extension' | 'source' | 'size_range'>('global');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  
  const [selectedExts, setSelectedExts] = useState<string[]>([]);
  const [selectedRanges, setSelectedRanges] = useState<string[]>(SIZE_RANGES);
  
  const { data: snapshots, isLoading, isError } = useQuery({
    queryKey: ['evolution'],
    queryFn: fetchEvolution,
  });

  // Extract all existing extensions from first load
  const allExts = useMemo(() => {
    if (!snapshots) return [];
    const set = new Set<string>();
    snapshots.forEach(s => Object.keys(s.by_extension || {}).forEach(e => set.add(e)));
    const sorted = Array.from(set).sort();
    if (selectedExts.length === 0) setSelectedExts(sorted.slice(0, 5)); // default top 5
    return sorted;
  }, [snapshots, selectedExts.length]);

  const filteredSnapshots = useMemo(() => {
    if (!snapshots) return [];
    return snapshots.filter(s => {
      if (dateFrom && s.timestamp < dateFrom) return false;
      if (dateTo && s.timestamp > dateTo + 'T23:59:59') return false;
      return true;
    });
  }, [snapshots, dateFrom, dateTo]);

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
    const keys = Object.keys(chartData[0]).filter(k => k !== 'date' && k !== 'rawTimestamp');
    return keys;
  }, [chartData]);

  if (isLoading) return <div className="p-16 text-center"><Spinner className="w-8 h-8" /></div>;
  if (isError) return <div className="p-16 text-center text-danger">Erreur serveur.</div>;
  if (!snapshots?.length) return <div className="p-16 text-center text-text3"><div className="text-4xl mb-4">📊</div><h3>Aucun snapshot</h3></div>;

  return (
    <div className="animate-in fade-in duration-500">
      <div className="flex flex-wrap items-center gap-3 mb-6 p-4 bg-surface border border-border rounded-xl">
        <select value={metric} onChange={e => setMetric(e.target.value as 'count'|'size')} className="px-3 py-2 bg-bg3 border border-border2 rounded text-sm text-text outline-none focus:border-accent">
          <option value="count">Nombre de fichiers</option>
          <option value="size">Taille totale</option>
        </select>
        
        <span className="text-text3 text-sm px-1">par</span>
        
        <select value={dimension} onChange={e => setDimension(e.target.value as any)} className="px-3 py-2 bg-bg3 border border-border2 rounded text-sm text-text outline-none focus:border-accent">
          <option value="global">Global</option>
          <option value="extension">Extension</option>
          <option value="source">Source NAS</option>
          <option value="size_range">Tranche de taille</option>
        </select>

        <div className="flex-1" />

        <div className="flex items-center gap-2">
          <input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} className="px-2 py-1.5 bg-bg3 border border-border2 rounded text-sm text-text custom-date-input" />
          <span className="text-text3 text-sm">à</span>
          <input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)} className="px-2 py-1.5 bg-bg3 border border-border2 rounded text-sm text-text custom-date-input" />
        </div>
      </div>

      {dimension === 'extension' && (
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

      {dimension === 'size_range' && (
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

      <div className="h-[400px] w-full bg-surface border border-border rounded-xl p-4 mb-6 pt-6">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
            <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 12 }} tickLine={false} />
            <YAxis stroke="#64748b" tick={{ fill: '#64748b', fontSize: 12 }} tickLine={false} tickFormatter={val => metric === 'size' ? fmtSize(val) : val.toLocaleString('fr-FR')} width={80} />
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
      </div>

      <div className="overflow-x-auto rounded-[12px] border border-border">
        <table className="w-full border-collapse text-[0.85rem] text-left">
          <thead>
            <tr>
              <th className="p-3 font-semibold text-text3 bg-bg3 border-b border-border">Date</th>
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
    </div>
  );
};
