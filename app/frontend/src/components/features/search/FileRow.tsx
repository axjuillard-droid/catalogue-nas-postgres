import { useState } from 'react';
import { FileRecord } from '../../../types';
import { TagPill, TagEditor } from './TagEditor';
import { Copy, File, FileText, Image, Video, Table, Archive, Code2, Music } from 'lucide-react';
import { useSearchStore } from '../../../store/searchStore';

const fmtDate = (d?: string) => {
  if (!d) return '—';
  return new Date(d).toLocaleDateString('fr-FR', { day: '2-digit', month: 'short', year: 'numeric' });
};

const fmtSize = (n?: number) => {
  if (!n) return '—';
  if (n >= 1e12) return (n / 1e12).toFixed(2) + ' To';
  if (n >= 1e9) return (n / 1e9).toFixed(2) + ' Go';
  if (n >= 1e6) return (n / 1e6).toFixed(1) + ' Mo';
  if (n >= 1e3) return (n / 1e3).toFixed(0) + ' Ko';
  return n + ' o';
};

const getFileIcon = (ext?: string) => {
  const e = (ext || '').toLowerCase().replace(/^\./, '');
  const props = { className: "w-4 h-4", strokeWidth: 1.5 };
  if (['jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp'].includes(e)) return <Image {...props} className="text-accent" />;
  if (e === 'pdf') return <FileText {...props} className="text-danger" />;
  if (['mp4', 'avi', 'mkv', 'mov', 'wmv'].includes(e)) return <Video {...props} className="text-purple-400" />;
  if (['xls', 'xlsx', 'csv'].includes(e)) return <Table {...props} className="text-green-400" />;
  if (['doc', 'docx'].includes(e)) return <FileText {...props} className="text-blue-400" />;
  if (['zip', 'rar', '7z', 'tar', 'gz'].includes(e)) return <Archive {...props} className="text-yellow-400" />;
  if (['js', 'ts', 'tsx', 'jsx', 'py', 'html', 'css', 'json', 'yml', 'yaml', 'sql'].includes(e)) return <Code2 {...props} className="text-text3" />;
  if (['mp3', 'wav', 'flac'].includes(e)) return <Music {...props} className="text-pink-400" />;
  return <File {...props} className="text-text3" />;
};

export const FileRow = ({ file }: { file: FileRecord }) => {
  const [editorOpen, setEditorOpen] = useState(false);
  const [isNameExpanded, setIsNameExpanded] = useState(false);
  const [isPathExpanded, setIsPathExpanded] = useState(false);
  const q = useSearchStore(state => state.q) || '';

  const showExpandedName = isNameExpanded || (q && file.nom_fichier.toLowerCase().includes(q.toLowerCase()));
  const showExpandedPath = isPathExpanded || (q && file.chemin_complet.toLowerCase().includes(q.toLowerCase()));

  const highlightText = (text: string, search: string) => {
    if (!search) return <span>{text}</span>;
    const escapedSearch = search.replace(/[-[\]{}()*+?.,\\^$|#\s]/g, '\\$&');
    const parts = text.split(new RegExp(`(${escapedSearch})`, 'gi'));
    return (
      <span>
        {parts.map((part, i) => 
          part.toLowerCase() === search.toLowerCase() 
            ? <mark key={i} className="bg-[#fef08a] text-[#1e293b] font-bold px-0.5 rounded-sm">{part}</mark> 
            : part
        )}
      </span>
    );
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(file.chemin_complet || '');
  };

  return (
    <tr className="border-b border-border hover:bg-surface transition-colors group">
      <td className="p-3">
        <div className="flex items-center gap-2">
          <div className="flex items-center justify-center w-6 h-6 rounded bg-surface2 border border-border/50 shrink-0">
            {getFileIcon(file.extension)}
          </div>
          <span 
            onClick={() => setIsNameExpanded(!isNameExpanded)}
            className={`font-medium cursor-pointer transition-all hover:text-accent ${showExpandedName ? 'break-all' : 'truncate max-w-[240px] block'} text-[0.85rem]`}
            title={showExpandedName ? "Cliquez pour réduire" : file.nom_fichier}
          >
            {highlightText(file.nom_fichier, q)}
          </span>
        </div>
      </td>

      <td className="p-3">
        <div className="flex items-center gap-2">
          <span 
            onClick={() => setIsPathExpanded(!isPathExpanded)}
            className={`cursor-pointer transition-all hover:text-text2 font-jetbrains ${showExpandedPath ? 'break-all' : 'truncate max-w-[320px] block'} text-[0.78rem] text-text3`}
            title={showExpandedPath ? "Cliquez pour réduire" : file.chemin_complet}
          >
            {highlightText(file.chemin_complet, q)}
          </span>
          <button onClick={handleCopy} className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-surface2 text-text3 hover:text-text transition-all" title="Copier le chemin">
            <Copy className="w-3.5 h-3.5" />
          </button>
        </div>
      </td>
      <td className="p-3">
        {file.extension ? <span className="inline-block px-2 py-0.5 rounded-full text-[0.68rem] font-semibold font-jetbrains bg-[rgba(108,143,255,0.15)] text-accent uppercase tracking-wider">{file.extension}</span> : '—'}
      </td>
      <td className="p-3 whitespace-nowrap text-[0.85rem] font-medium">{fmtSize(file.taille)}</td>
      <td className="p-3 whitespace-nowrap text-[0.85rem]">{fmtDate(file.date_modification)}</td>
      <td className="p-3">
        <span className="inline-block px-2 py-0.5 rounded-full text-[0.68rem] font-semibold bg-[rgba(167,139,250,0.15)] text-accent2">
          {file.nas_origine || '?'}
        </span>
      </td>
      <td className="p-3 relative">
        <div className="flex flex-wrap gap-1 items-center">
          {file.tags?.map(t => <TagPill key={t} tag={t} />)}
          <button onClick={() => setEditorOpen(true)} className="px-1.5 py-0.5 rounded-full border border-dashed border-border2 text-text3 text-[0.65rem] hover:text-accent hover:border-accent transition-colors" title="Modifier les tags">
            ＋
          </button>
        </div>
        {editorOpen && <TagEditor fileId={file.id} currentTags={file.tags || []} onClose={() => setEditorOpen(false)} />}
      </td>
      <td className="p-3">
        {file.est_vide && <span className="inline-block px-2 py-0.5 rounded-full text-[0.68rem] bg-danger/15 text-danger">Vide</span>}
      </td>
    </tr>
  );
};
