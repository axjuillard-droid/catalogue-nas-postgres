import { useState } from 'react';
import { FileRecord } from '../../../types';
import { TagPill, TagEditor } from './TagEditor';
import { Copy, FolderOpen } from 'lucide-react';
import { ThumbnailPreview } from './ThumbnailPreview';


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

export const FileRow = ({ file }: { file: FileRecord }) => {
  const [editorOpen, setEditorOpen] = useState(false);

  const fileLink = `file:///${(file.chemin_complet || '').replace(/\\/g, '/').split('/').map((part, i) => i === 0 ? part : encodeURIComponent(part)).join('/')}`;

  const handleCopy = () => {
    navigator.clipboard.writeText(file.chemin_complet || '');
  };

  return (
    <tr className="border-b border-border hover:bg-surface transition-colors group">
      <td className="p-3">
        <div className="flex items-center gap-2">
          <ThumbnailPreview filePath={file.chemin_complet} extension={file.extension} />
          <span title={file.nom_fichier} className="font-medium max-w-[240px] truncate text-[0.85rem]">
            {file.nom_fichier}
          </span>
        </div>
      </td>

      <td className="p-3">
        <div className="flex items-center gap-2">
          <span className="truncate max-w-[320px] text-[0.78rem] text-text3 font-jetbrains hover:text-text2" title={file.chemin_complet}>
            {file.chemin_complet}
          </span>
          <button onClick={handleCopy} className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-surface2 text-text3 hover:text-text transition-all" title="Copier le chemin">
            <Copy className="w-3.5 h-3.5" />
          </button>
          <a href={fileLink} target="_blank" rel="noreferrer" className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-surface2 text-accent transition-all" title="Ouvrir le fichier">
            <FolderOpen className="w-3.5 h-3.5" />
          </a>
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
