import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchHeaviest } from '../../../api/files';
import { useSources } from '../../../hooks/useSearch';
import { Spinner } from '../../ui/Spinner';
import { Copy, Download } from 'lucide-react';
import { TagPill } from '../search/TagEditor';
import { FileRecord } from '../../../types';

const extIcon = (ext?: string) => {
  const e = ext?.toLowerCase();
  const icons: Record<string, string> = { pdf:'📄', mp4:'🎬', mkv:'🎬', avi:'🎬', mov:'🎬', jpg:'🖼️', jpeg:'🖼️', png:'🖼️', gif:'🖼️', webp:'🖼️', docx:'📝', xlsx:'📊', csv:'📊', zip:'📦', txt:'📋' };
  return icons[e || ''] || '📎';
};

const fmtSize = (n?: number) => {
  if (!n) return '—';
  if (n >= 1e12) return (n / 1e12).toFixed(2) + ' To';
  if (n >= 1e9) return (n / 1e9).toFixed(2) + ' Go';
  if (n >= 1e6) return (n / 1e6).toFixed(1) + ' Mo';
  if (n >= 1e3) return (n / 1e3).toFixed(0) + ' Ko';
  return n + ' o';
};

const HeavyFileRow = ({ f, index }: { f: FileRecord; index: number }) => {
  const [isNameExpanded, setIsNameExpanded] = useState(false);
  const [isPathExpanded, setIsPathExpanded] = useState(false);

  return (
    <div className="flex items-center gap-3 p-3 px-4 bg-surface border border-border rounded-radius hover:bg-surface2 hover:border-border2 hover:translate-x-1 transition-all group">
      <div className="text-[0.75rem] font-bold text-text3 w-6 text-right">#{index + 1}</div>
      <div className="flex-1 min-w-0">
        <div 
          onClick={() => setIsNameExpanded(!isNameExpanded)}
          className={`font-medium cursor-pointer transition-all hover:text-accent text-[0.95rem] ${isNameExpanded ? 'break-all' : 'truncate'}`}
          title={isNameExpanded ? "Cliquez pour réduire" : f.nom_fichier}
        >
          {extIcon(f.extension)} {f.nom_fichier}
        </div>
        <div 
          onClick={() => setIsPathExpanded(!isPathExpanded)}
          className={`text-[0.72rem] text-text3 cursor-pointer transition-all hover:text-text2 font-jetbrains mt-0.5 ${isPathExpanded ? 'break-all' : 'truncate'}`}
          title={isPathExpanded ? "Cliquez pour réduire" : f.chemin_complet}
        >
          {f.chemin_complet}
        </div>
        {f.tags && f.tags.length > 0 && (
          <div className="flex flex-wrap gap-1 mt-1.5">
            {f.tags.map(t => <TagPill key={t} tag={t} />)}
          </div>
        )}
      </div>
      <span className="inline-block px-2 py-0.5 rounded-full text-[0.68rem] font-semibold bg-[rgba(167,139,250,0.15)] text-accent2 mr-2 border border-[rgba(167,139,250,0.3)]">
        {f.nas_origine || '?'}
      </span>
      <div className="text-[0.9rem] font-bold text-accent whitespace-nowrap min-w-[70px] text-right">{fmtSize(f.taille)}</div>
      
      <button onClick={() => navigator.clipboard.writeText(f.chemin_complet)} className="opacity-0 group-hover:opacity-100 p-1.5 rounded bg-surface border border-border text-text3 hover:text-text transition-all" title="Copier le chemin">
        <Copy className="w-4 h-4" />
      </button>
    </div>
  );
};

export const HeavyFilesTab = () => {
  const [source, setSource] = useState('');
  const [n, setN] = useState(10);
  
  const { data: sources } = useSources();
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['heaviest', n, source],
    queryFn: () => fetchHeaviest(n, source),
  });

  const exportHeavyCSV = () => {
    const params = new URLSearchParams({ source, sort: 'taille', order: 'desc', size: n.toString() });
    window.location.href = '/api/export/csv?' + params.toString();
  };

  return (
    <div className="animate-in fade-in duration-500">
      <div className="flex flex-wrap items-center gap-3 mb-5">
        <select 
          value={source}
          onChange={(e) => setSource(e.target.value)}
          className="py-2.5 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none cursor-pointer min-w-[160px] focus:border-accent"
        >
          <option value="" className="bg-bg2">Toutes les sources</option>
          {sources?.map(s => <option key={s} value={s} className="bg-bg2">{s}</option>)}
        </select>
        
        <select 
          value={n}
          onChange={(e) => setN(Number(e.target.value))}
          className="py-2.5 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none cursor-pointer focus:border-accent"
        >
          <option value={10} className="bg-bg2">Top 10</option>
          <option value={20} className="bg-bg2">Top 20</option>
          <option value={50} className="bg-bg2">Top 50</option>
        </select>
        
        <button 
          onClick={exportHeavyCSV}
          className="flex items-center gap-1.5 px-3 py-2 text-[0.85rem] bg-surface border border-border2 text-text2 rounded hover:bg-surface2 hover:text-text transition-colors"
        >
          <Download className="w-4 h-4" /> Exporter CSV
        </button>
      </div>

      <div className="flex flex-col gap-2">
        {isLoading && (
          <div className="text-center p-16 text-text3">
            <Spinner className="w-8 h-8" />
          </div>
        )}
        
        {isError && (
          <div className="text-center p-16 text-danger">
            <div className="text-4xl mb-4">⚡</div>
            <h3 className="font-semibold">{error?.message || "Erreur de chargement"}</h3>
          </div>
        )}

        {data?.length === 0 && !isLoading && (
          <div className="text-center p-16 text-text3">
            <div className="text-5xl mb-4">🔭</div>
            <h3 className="text-text2 font-semibold">Aucun fichier trouvé</h3>
          </div>
        )}

        {data?.map((f, i) => (
          <HeavyFileRow key={f.id} f={f} index={i} />
        ))}
      </div>
    </div>
  );
};
