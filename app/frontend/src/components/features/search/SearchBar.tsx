import { Search, ChevronDown } from 'lucide-react';
import { useSearchStore } from '../../../store/searchStore';
import { useSources, useTagsList } from '../../../hooks/useSearch';
import { useState, useRef, useEffect } from 'react';
import { cn } from '../../ui/Card';

const PREDEFINED_TAGS = ["à archiver", "projet terminé", "doublon probable", "à vérifier", "important", "temporaire"];

export const SearchBar = () => {
  const { q, source, ext, tags, date_mode, date_start, date_end, setQuery, setFilters, toggleTag, reset } = useSearchStore();
  const { data: sources } = useSources();
  const { data: serverTags } = useTagsList();
  
  const [tagDropdownOpen, setTagDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setTagDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const allTags = Array.from(new Set([...PREDEFINED_TAGS, ...(serverTags || [])]));

  return (
    <div className="flex flex-wrap items-center gap-2.5 mb-5 w-full">
      <div className="flex-1 min-w-[220px] relative">
        <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-text3 pointer-events-none" />
        <input 
          type="search" 
          value={q || ''}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Nom de fichier, chemin, extension…" 
          className="w-full py-2.5 pl-10 pr-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none transition-all focus:border-accent focus:shadow-[0_0_0_3px_rgba(108,143,255,0.15)]"
        />
      </div>

      <select 
        value={source || ''}
        onChange={(e) => setFilters({ source: e.target.value })}
        className="py-2.5 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none cursor-pointer min-w-[140px] focus:border-accent transition-colors"
      >
        <option value="" className="bg-bg2">Toutes les sources</option>
        {sources?.map(s => <option key={s} value={s} className="bg-bg2">{s}</option>)}
      </select>

      <select 
        value={ext || ''}
        onChange={(e) => setFilters({ ext: e.target.value })}
        className="py-2.5 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none cursor-pointer min-w-[140px] focus:border-accent transition-colors"
      >
        <option value="" className="bg-bg2">Toutes extensions</option>
        <option value="pdf" className="bg-bg2">PDF</option>
        <option value="mp4" className="bg-bg2">MP4</option>
        <option value="jpg" className="bg-bg2">JPG</option>
        <option value="png" className="bg-bg2">PNG</option>
        <option value="docx" className="bg-bg2">DOCX</option>
        <option value="xlsx" className="bg-bg2">XLSX</option>
        <option value="zip" className="bg-bg2">ZIP</option>
        <option value="txt" className="bg-bg2">TXT</option>
      </select>

      <div className="relative" ref={dropdownRef}>
        <button 
          onClick={() => setTagDropdownOpen(!tagDropdownOpen)}
          className={cn(
            "flex items-center justify-between gap-1.5 py-2.5 px-3.5 bg-surface border border-border2 rounded-radius text-text2 text-sm cursor-pointer min-w-[140px] hover:border-accent transition-colors",
            tags?.length ? "border-accent text-text" : ""
          )}
        >
          <span>{tags?.length ? `Tags (${tags.length})` : 'Tags'}</span>
          <ChevronDown className="w-4 h-4" />
        </button>
        
        {tagDropdownOpen && (
          <div className="absolute top-full left-0 mt-1 z-50 bg-bg2 border border-border2 rounded-radius p-2 min-w-[200px] max-h-[240px] overflow-y-auto shadow-custom">
            {allTags.map(tag => (
              <label key={tag} className="flex items-center gap-2 px-2 py-1.5 rounded-md cursor-pointer text-[0.82rem] hover:bg-surface2 transition-colors">
                <input 
                  type="checkbox" 
                  checked={tags?.includes(tag) || false}
                  onChange={() => toggleTag(tag)}
                  className="accent-accent"
                />
                <span className="text-xs px-2 py-0.5 rounded-full border border-border2 bg-surface">
                  {tag}
                </span>
              </label>
            ))}
          </div>
        )}
      </div>

      <button onClick={() => reset()} className="px-5 py-2.5 bg-surface border border-border2 text-text2 rounded-radius text-sm font-semibold hover:bg-surface2 hover:text-text transition-colors">
        Réinitialiser
      </button>

      {/* Filtre de date */}
      <div className="flex flex-wrap items-center gap-2.5 w-full mt-2 border-t border-border2 pt-4">
        <span className="text-[0.78rem] text-text3 font-medium uppercase tracking-wider">Date modification :</span>
        
        <select
          value={date_mode || ''}
          onChange={(e) => setFilters({ date_mode: e.target.value, date_start: '', date_end: '' })}
          className="py-2 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none cursor-pointer min-w-[150px] focus:border-accent transition-colors"
        >
          <option value="" className="bg-bg2">Toutes les dates</option>
          <option value="between" className="bg-bg2">Entre deux dates...</option>
          <option value="after" className="bg-bg2">Après le...</option>
          <option value="before" className="bg-bg2">Avant le...</option>
        </select>

        {date_mode === 'after' && (
          <input
            type="date"
            value={date_start || ''}
            onChange={(e) => setFilters({ date_start: e.target.value })}
            className="py-2 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none focus:border-accent text-text"
          />
        )}

        {date_mode === 'before' && (
          <input
            type="date"
            value={date_end || ''}
            onChange={(e) => setFilters({ date_end: e.target.value })}
            className="py-2 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none focus:border-accent text-text"
          />
        )}

        {date_mode === 'between' && (
          <div className="flex items-center gap-2">
            <input
              type="date"
              value={date_start || ''}
              onChange={(e) => setFilters({ date_start: e.target.value })}
              className="py-2 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none focus:border-accent text-text"
            />
            <span className="text-sm text-text3">au</span>
            <input
              type="date"
              value={date_end || ''}
              onChange={(e) => setFilters({ date_end: e.target.value })}
              className="py-2 px-3.5 bg-surface border border-border2 rounded-radius text-text text-sm outline-none focus:border-accent text-text"
            />
          </div>
        )}
      </div>
    </div>
  );
};
