import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchCleanupScan, deleteCleanupFiles } from '../../../api/cleanup';
import { Spinner } from '../../ui/Spinner';
import { Copy, Download, AlertCircle } from 'lucide-react';

const CATEGORY_META: Record<string, { icon: string, name: string, color: string }> = {
  fichiers_vides:       { icon:'❌', name:'Fichiers vides',         color:'text-danger' },
  doublons:             { icon:'📋', name:'Doublons',                color:'text-warn' },
  extensions_parasites: { icon:'🗑️', name:'Extensions parasites',   color:'text-accent2' },
  non_modifies_anciens: { icon:'🕰️', name:'Fichiers anciens',       color:'text-text3' },
  tres_petits:          { icon:'🔸', name:'Très petits',            color:'text-accent' },
};

const fmtSize = (n?: number) => {
  if (!n) return '—';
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

export const CleanupTab = () => {
  const queryClient = useQueryClient();
  const [years, setYears] = useState(2);
  const [report, setReport] = useState<any>(null);
  const [currentCategory, setCurrentCategory] = useState<string | null>(null);
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set());

  const { mutateAsync: scan, isPending: isScanning, error: scanError } = useMutation({
    mutationFn: () => fetchCleanupScan({ years }),
    onSuccess: (data) => {
      setReport(data);
      setCurrentCategory(null);
      setSelectedPaths(new Set());
    }
  });

  const { mutateAsync: deleteFiles, isPending: isDeleting } = useMutation({
    mutationFn: (paths: string[]) => deleteCleanupFiles(paths),
    onSuccess: () => {
      // Invalider le cache global pour rafraîchir le Dashboard et la Recherche
      queryClient.invalidateQueries();
      // Re-scan after success
      scan();
    }
  });

  const handleSelectAll = (checked: boolean, paths: string[]) => {
    if (checked) {
      setSelectedPaths(new Set([...selectedPaths, ...paths]));
    } else {
      const newSet = new Set(selectedPaths);
      paths.forEach(p => newSet.delete(p));
      setSelectedPaths(newSet);
    }
  };

  const handleSelect = (checked: boolean, path: string) => {
    const newSet = new Set(selectedPaths);
    if (checked) newSet.add(path);
    else newSet.delete(path);
    setSelectedPaths(newSet);
  };

  const exportCSV = () => {
    if (!report) return;
    const rows: any[] = [];
    Object.entries(report.categories || {}).forEach(([catKey, catData]: [string, any]) => {
      if (catKey === 'doublons') {
        (catData.groups || []).forEach((g: any) => (g.files || []).forEach((f: any) => rows.push({ ...f, categorie: catKey })));
      } else {
        (catData.files || []).forEach((f: any) => rows.push({ ...f, categorie: catKey }));
      }
    });

    const header = 'chemin,taille,extension,date_modification,nas_origine,categorie_detection\n';
    const body = rows.map(r => 
      [r.chemin||'', r.taille||0, r.extension||'', r.date_modification||'', r.nas_origine||'', r.categorie||'']
        .map(v => `"${String(v).replace(/"/g, '""')}"`)
        .join(',')
    ).join('\n');

    const blob = new Blob(['\uFEFF' + header + body], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `cleanup_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const executeDelete = async () => {
    const pathsArr = Array.from(selectedPaths);
    if (pathsArr.length === 0) return;
    if (window.confirm(`Supprimer définitivement ${pathsArr.length} fichier(s) ? Cette action est irréversible.`)) {
      await deleteFiles(pathsArr);
    }
  };

  const renderFilesTable = (files: any[]) => {
    const allPaths = files.map(f => f.chemin);
    const allSelected = allPaths.length > 0 && allPaths.every(p => selectedPaths.has(p));

    return (
      <div className="overflow-x-auto rounded-[12px] border border-border">
        <table className="w-full border-collapse text-[0.85rem] text-left">
          <thead>
            <tr>
              <th className="p-3 bg-bg3 border-b border-border w-10">
                <input type="checkbox" checked={allSelected} onChange={e => handleSelectAll(e.target.checked, allPaths)} className="accent-accent" />
              </th>
              <th className="p-3 text-[0.72rem] font-semibold uppercase tracking-wider text-text3 bg-bg3 border-b border-border">Chemin</th>
              <th className="p-3 text-[0.72rem] font-semibold uppercase tracking-wider text-text3 bg-bg3 border-b border-border">Ext.</th>
              <th className="p-3 text-[0.72rem] font-semibold uppercase tracking-wider text-text3 bg-bg3 border-b border-border">Taille</th>
              <th className="p-3 text-[0.72rem] font-semibold uppercase tracking-wider text-text3 bg-bg3 border-b border-border">Modifié</th>
              <th className="p-3 text-[0.72rem] font-semibold uppercase tracking-wider text-text3 bg-bg3 border-b border-border"></th>
            </tr>
          </thead>
          <tbody>
            {files.map(f => (
              <tr key={f.chemin} className="border-b border-border hover:bg-surface">
                <td className="p-3"><input type="checkbox" checked={selectedPaths.has(f.chemin)} onChange={e => handleSelect(e.target.checked, f.chemin)} className="accent-accent" /></td>
                <td className="p-3"><div className="truncate max-w-[380px]" title={f.chemin}>{f.chemin}</div></td>
                <td className="p-3">{f.extension && <span className="inline-block px-2 py-0.5 rounded-full text-[0.68rem] bg-[rgba(108,143,255,0.15)] text-accent uppercase">{f.extension}</span>}</td>
                <td className="p-3 whitespace-nowrap">{fmtSize(f.taille)}</td>
                <td className="p-3 whitespace-nowrap">{fmtDate(f.date_modification)}</td>
                <td className="p-3">
                  <div className="flex gap-2">
                    <button onClick={() => navigator.clipboard.writeText(f.chemin)} className="p-1 rounded bg-surface border border-border text-text3 hover:text-text"><Copy className="w-3.5 h-3.5" /></button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  const renderDetail = () => {
    if (!currentCategory || !report?.categories?.[currentCategory]) return null;
    const catData = report.categories[currentCategory];
    const meta = CATEGORY_META[currentCategory] || { icon: '📁', name: currentCategory, color: 'text-text' };

    return (
      <div className="mt-8">
        <h3 className="text-xl font-bold mb-4 flex items-center gap-2">
          {meta.icon} {meta.name}
        </h3>
        
        {currentCategory === 'doublons' ? (
          <div className="flex flex-col gap-6">
            {(catData.groups || []).map((g: any) => (
              <div key={g.key}>
                <div className="text-[0.78rem] text-text3 mb-1.5 px-1.5 flex items-center">
                  👥 <span className="truncate max-w-[500px] ml-1 mr-2">{g.key}</span> — {g.count} exemplaires
                </div>
                {renderFilesTable(g.files)}
              </div>
            ))}
          </div>
        ) : (
          renderFilesTable(catData.files || [])
        )}
      </div>
    );
  };

  return (
    <div className="animate-in fade-in duration-500 pb-20">
      <div className="flex items-center gap-4 bg-surface border border-border rounded-xl p-5 mb-8">
        <div className="flex-1">
          <h2 className="text-lg font-bold mb-1 flex items-center gap-2"><div className="w-6 h-6 flex justify-center items-center bg-accent text-white rounded"><AlertCircle className="w-4 h-4" /></div> Mode Nettoyage</h2>
          <p className="text-sm text-text3">Detecte les fichiers inutiles (doublons, vides, parasites). L'analyse est en lecture séléctive (Dry-run).</p>
        </div>
        <div className="flex items-center gap-3 border-l border-border pl-6">
          <div className="text-sm text-text2 flex items-center gap-2">
            Anciens de
            <input type="number" min="1" value={years} onChange={e => setYears(Number(e.target.value))} className="w-16 bg-bg text-text border border-border2 rounded px-2 py-1 text-center font-bold outline-none" />
            ans
          </div>
          <button 
            onClick={() => scan()}
            disabled={isScanning}
            className="bg-gradient-to-br from-danger to-warn text-white font-bold px-6 py-2.5 rounded-lg border border-[rgba(255,255,255,0.2)] shadow-custom hover:opacity-90 disabled:opacity-50 transition-all flex items-center justify-center min-w-[140px]"
          >
            {isScanning ? <Spinner className="w-4 h-4 border-white border-t-transparent" /> : "Lancer l'analyse"}
          </button>
        </div>
      </div>

      {scanError && <div className="text-danger p-4 bg-danger/10 border border-danger/20 rounded-xl mb-6">❌ Erreur lors de l'analyse : {scanError.message}</div>}

      {report && (
        <>
          <div className="flex justify-between items-center mb-6">
            <span className="text-sm font-semibold text-text2">✅ Analyse terminée — {report.summary?.total_candidates?.toLocaleString('fr-FR')} candidats détectés</span>
            {report.summary?.total_candidates > 0 && <button onClick={exportCSV} className="flex items-center gap-1.5 px-3 py-1.5 text-[0.78rem] bg-surface border border-border2 text-text2 rounded hover:bg-surface2 hover:text-text transition-colors"><Download className="w-3.5 h-3.5" /> Exporter rapport CSV</button>}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4 mb-8">
            {Object.entries(report.categories || {}).map(([key, data]: [string, any]) => {
              const meta = CATEGORY_META[key] || { icon: '📁', name: key, color: 'text-text' };
              const count = key === 'doublons' ? data.count : data.count;
              const isActive = currentCategory === key;
              return (
                <div 
                  key={key} 
                  onClick={() => setCurrentCategory(key)}
                  className={`bg-surface border rounded-xl p-5 cursor-pointer transition-all hover:-translate-y-1 hover:shadow-custom ${isActive ? 'border-accent bg-accent/5' : 'border-border'}`}
                >
                  <div className="text-2xl mb-2">{meta.icon}</div>
                  <div className="text-xs text-text3 font-bold uppercase tracking-wide mb-1">{meta.name}</div>
                  <div className={`text-3xl font-black mb-1 ${meta.color}`}>{count?.toLocaleString('fr-FR') || 0}</div>
                  <div className="text-[0.75rem] text-text3 mt-2 border-t border-border pt-1">{fmtSize(data.total_size_bytes)} récupérables</div>
                </div>
              );
            })}
          </div>

          {renderDetail()}
        </>
      )}

      {selectedPaths.size > 0 && (
        <div className="fixed bottom-0 left-0 right-0 p-4 pl-64 flex justify-center z-50 pointer-events-none">
          <div className="bg-surface border border-danger/40 rounded-xl p-3 px-6 shadow-[0_10px_30px_rgba(239,68,68,0.2)] flex items-center gap-6 pointer-events-auto animate-in slide-in-from-bottom-10">
            <div className="font-bold text-text">
              <span className="text-danger bg-danger/10 px-2 py-0.5 rounded mr-2">{selectedPaths.size}</span>
              fichiers sélectionnés
            </div>
            <button 
              disabled={isDeleting}
              onClick={executeDelete}
              className="bg-danger text-white px-5 py-2 rounded-lg font-bold text-sm shadow hover:bg-red-600 transition-colors flex items-center gap-2"
            >
              {isDeleting ? <Spinner className="w-4 h-4 border-white border-t-transparent" /> : <>🗑 Supprimer définitivement</>}
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
