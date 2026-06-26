import { Search, ChevronDown } from 'lucide-react';
import { useSearchStore } from '../../../store/searchStore';
import { useSources, useTagsList } from '../../../hooks/useSearch';
import { useState, useRef, useEffect } from 'react';
import { cn } from '../../ui/Card';

const PREDEFINED_TAGS = ["à archiver", "projet terminé", "doublon probable", "à vérifier", "important", "temporaire"];
const COMMON_EXTENSIONS = ["pdf", "mp4", "jpg", "png", "docx", "xlsx", "zip", "txt"];

export const SearchBar = () => {
  const { q, source, ext, tags, date_mode, date_start, date_end, setQuery, setFilters, toggleTag, toggleSource, toggleExtension, reset } = useSearchStore();
  const { data: sources } = useSources();
  const { data: serverTags } = useTagsList();
  
  const [tagDropdownOpen, setTagDropdownOpen] = useState(false);
  const [sourceDropdownOpen, setSourceDropdownOpen] = useState(false);
  const [extDropdownOpen, setExtDropdownOpen] = useState(false);

  const dropdownRef = useRef<HTMLDivElement>(null);
  const sourceDropdownRef = useRef<HTMLDivElement>(null);
  const extDropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setTagDropdownOpen(false);
      }
      if (sourceDropdownRef.current && !sourceDropdownRef.current.contains(e.target as Node)) {
        setSourceDropdownOpen(false);
      }
      if (extDropdownRef.current && !extDropdownRef.current.contains(e.target as Node)) {
        setExtDropdownOpen(false);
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

      {/* Dropdown Sources Multi-choix */}
      <div className="relative" ref={sourceDropdownRef}>
        <button 
          onClick={() => setSourceDropdownOpen(!sourceDropdownOpen)}
          className={cn(
            "flex items-center justify-between gap-1.5 py-2.5 px-3.5 bg-surface border border-border2 rounded-radius text-text2 text-sm cursor-pointer min-w-[160px] hover:border-accent transition-colors",
            source?.length ? "border-accent text-text" : ""
          )}
        >
          <span>{source?.length ? `Sources (${source.length})` : 'Toutes les sources'}</span>
          <ChevronDown className="w-4 h-4" />
        </button>
        
        {sourceDropdownOpen && (
          <div className="absolute top-full left-0 mt-1 z-50 bg-bg2 border border-border2 rounded-radius p-2 min-w-[200px] max-h-[240px] overflow-y-auto shadow-custom">
            {sources && sources.length > 0 ? (
              sources.map(src => (
                <label key={src} className="flex items-center gap-2 px-2 py-1.5 rounded-md cursor-pointer text-[0.82rem] hover:bg-surface2 transition-colors">
                  <input 
                    type="checkbox" 
                    checked={source?.includes(src) || false}
                    onChange={() => toggleSource(src)}
                    className="accent-accent"
                  />
                  <span className="text-xs px-2 py-0.5 rounded-full border border-border2 bg-surface text-text2">
                    {src}
                  </span>
                </label>
              ))
            ) : (
              <div className="text-xs text-text3 p-2 text-center">Aucune source disponible</div>
            )}
          </div>
        )}
      </div>

      {/* Dropdown Extensions Multi-choix */}
      <div className="relative" ref={extDropdownRef}>
        <button 
          onClick={() => setExtDropdownOpen(!extDropdownOpen)}
          className={cn(
            "flex items-center justify-between gap-1.5 py-2.5 px-3.5 bg-surface border border-border2 rounded-radius text-text2 text-sm cursor-pointer min-w-[160px] hover:border-accent transition-colors",
            ext?.length ? "border-accent text-text" : ""
          )}
        >
          <span>{ext?.length ? `Extensions (${ext.length})` : 'Toutes extensions'}</span>
          <ChevronDown className="w-4 h-4" />
        </button>
        
        {extDropdownOpen && (
          <div className="absolute top-full left-0 mt-1 z-50 bg-bg2 border border-border2 rounded-radius p-2 min-w-[180px] max-h-[240px] overflow-y-auto shadow-custom">
            {COMMON_EXTENSIONS.map(extension => (
              <label key={extension} className="flex items-center gap-2 px-2 py-1.5 rounded-md cursor-pointer text-[0.82rem] hover:bg-surface2 transition-colors">
                <input 
                  type="checkbox" 
                  checked={ext?.includes(extension) || false}
                  onChange={() => toggleExtension(extension)}
                  className="accent-accent"
                />
                <span className="text-xs px-2 py-0.5 rounded-full border border-border2 bg-surface text-text2 uppercase font-jetbrains">
                  {extension}
                </span>
              </label>
            ))}
          </div>
        )}
      </div>

      {/* Dropdown Tags */}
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
