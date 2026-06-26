import { useSearchStore } from '../../../store/searchStore';
import { useSearch } from '../../../hooks/useSearch';
import { Download } from 'lucide-react';
import { cn } from '../../ui/Card';

export const Filters = () => {
  const { empty, sort, order, setFilters, q, tags, source, ext, date_mode, date_start, date_end } = useSearchStore();
  const { data } = useSearch();

  const exportCSV = () => {
    const params = new URLSearchParams();
    if (q) params.append('q', q);
    source?.forEach(s => params.append('source', s));
    ext?.forEach(e => params.append('ext', e));
    if (empty) params.append('empty', 'true');
    if (sort) params.append('sort', sort);
    if (order) params.append('order', order);
    if (date_mode) params.append('date_mode', date_mode);
    if (date_start) params.append('date_start', date_start);
    if (date_end) params.append('date_end', date_end);
    tags?.forEach(t => params.append('tags', t));

    window.location.href = '/api/export/csv?' + params.toString();
  };

  const hasFilters = Boolean(
    q || 
    (source && source.length > 0) || 
    (ext && ext.length > 0) || 
    empty || 
    (tags && tags.length > 0)
  );
  const showExport = hasFilters || (data?.total && data.total > 0);

  return (
    <div className="flex flex-wrap items-center gap-2.5 p-3.5 px-4 bg-surface border border-border rounded-radius mb-5">
      <span className="text-[0.78rem] text-text3 font-medium uppercase tracking-wider">Filtres rapides :</span>
      
      <button 
        onClick={() => setFilters({ empty: !empty })}
        className={cn(
          "flex items-center gap-1.5 px-3 py-1 rounded-full border bg-transparent text-text2 text-[0.78rem] transition-colors",
          empty 
            ? "bg-danger/15 border-danger/40 text-danger" 
            : "border-border2 hover:bg-surface2"
        )}
      >
        ⚠️ Fichiers vides seulement
      </button>

      <div className="flex-1 min-w-[20px]" />

      <div className="flex items-center gap-2">
        {showExport && (
          <button 
            onClick={exportCSV}
            className="flex items-center gap-1.5 px-3 py-1.5 text-[0.78rem] bg-surface border border-border2 text-text2 rounded hover:bg-surface2 hover:text-text transition-colors mr-2"
          >
            <Download className="w-3.5 h-3.5" /> Exporter CSV ({data?.total?.toLocaleString('fr-FR') || 0})
          </button>
        )}

        <span className="text-[0.8rem] text-text3">Trier par</span>
        <select 
          value={sort || 'date_modification'}
          onChange={(e) => setFilters({ sort: e.target.value })}
          className="py-1.5 px-2 bg-transparent text-[0.8rem] text-text outline-none focus:text-accent"
        >
          <option value="date_modification" className="bg-bg2">Date</option>
          <option value="taille" className="bg-bg2">Taille</option>
          <option value="nom_fichier.keyword" className="bg-bg2">Nom</option>
          <option value="extension" className="bg-bg2">Extension</option>
          <option value="nas_origine" className="bg-bg2">Source NAS</option>
        </select>
        
        <select 
          value={order || 'desc'}
          onChange={(e) => setFilters({ order: e.target.value as 'asc'|'desc' })}
          className="py-1.5 px-2 bg-transparent text-[0.8rem] text-text outline-none focus:text-accent"
        >
          <option value="desc" className="bg-bg2">↓ Desc</option>
          <option value="asc" className="bg-bg2">↑ Asc</option>
        </select>
      </div>
    </div>
  );
};
