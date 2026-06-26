import { useState, useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { runScan, fetchScanStatus, importCSV } from '../../../api/scan';
import { useSources } from '../../../hooks/useSearch';
import { Spinner } from '../../ui/Spinner';
import { Play, Upload, CheckCircle2, AlertCircle, FileText } from 'lucide-react';

export const ConfigTab = () => {
  const queryClient = useQueryClient();
  const [scanPath, setScanPath] = useState('');
  const [scanLabel, setScanLabel] = useState('');
  const [recreateIndex, setRecreateIndex] = useState(false);
  const { data: sources } = useSources();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [importMessage, setImportMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [scanMessage, setScanMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Polling du statut du scanneur toutes les 2 secondes si un scan est en cours
  const { data: scanStatus, refetch: refetchStatus } = useQuery({
    queryKey: ['scanStatus'],
    queryFn: fetchScanStatus,
    refetchInterval: (query) => {
      const state = query.state.data;
      return state?.status === 'running' ? 2000 : false;
    },
  });

  useEffect(() => {
    if (scanStatus?.status === 'success') {
      queryClient.invalidateQueries();
    }
  }, [scanStatus?.status, queryClient]);

  const { mutateAsync: startScan, isPending: isStarting } = useMutation({
    mutationFn: runScan,
    onSuccess: () => {
      refetchStatus();
    },
  });

  const { mutateAsync: uploadCSV, isPending: isUploading } = useMutation({
    mutationFn: importCSV,
    onSuccess: (data) => {
      setImportMessage({
        type: 'success',
        text: `Import réussi ! ${data.imported_count} fichiers ont été ajoutés ou mis à jour en base de données.`,
      });
      setSelectedFile(null);
      // Invalider le cache pour recharger tout le dashboard
      queryClient.invalidateQueries();
    },
    onError: (err: any) => {
      setImportMessage({
        type: 'error',
        text: `Erreur d'import : ${err.response?.data?.error || err.message}`,
      });
    },
  });

  const handleStartScan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scanPath || !scanLabel) return;
    try {
      setImportMessage(null);
      setScanMessage(null);
      await startScan({
        path: scanPath,
        label: scanLabel,
        recreate_index: recreateIndex,
      });
      setScanPath('');
      setScanLabel('');
      setRecreateIndex(false);
    } catch (err: any) {
      console.error(err);
      setScanMessage({
        type: 'error',
        text: err.response?.data?.error || err.message || "Impossible de lancer le scan.",
      });
    }
  };

  const handleImportCSV = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;
    setImportMessage(null);
    await uploadCSV(selectedFile);
  };

  const isScanning = scanStatus?.status === 'running';

  return (
    <div className="animate-in fade-in duration-500 max-w-[900px] mx-auto pb-20">
      <div className="mb-8">
        <h2 className="text-2xl font-black mb-2 bg-gradient-to-r from-accent to-accent2 bg-clip-text text-transparent">
          ⚙️ Configuration & Indexation
        </h2>
        <p className="text-text3 text-sm">
          Alimentez votre catalogue de fichiers en scannant des répertoires locaux/réseau ou en important un rapport CSV.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
        {/* Section Scan Interactif */}
        <div className="bg-surface border border-border rounded-xl p-6 shadow-custom flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-4">
              <div className="w-8 h-8 rounded-lg bg-[rgba(108,143,255,0.15)] flex items-center justify-center text-accent">
                <Play className="w-4 h-4" />
              </div>
              <h3 className="font-bold text-lg text-text">Lancer un Scan Interactif</h3>
            </div>
            
            <p className="text-xs text-text3 mb-6">
              Scannez directement un dossier sur votre machine. Le scanneur ajoutera les nouveaux fichiers et mettra à jour ceux modifiés.
            </p>

            {isScanning ? (
              <div className="bg-bg border border-accent/20 rounded-xl p-6 flex flex-col items-center justify-center text-center shadow-inner relative overflow-hidden">
                {/* Background glow */}
                <div className="absolute w-32 h-32 bg-accent/5 rounded-full filter blur-xl animate-pulse" />
                
                <Spinner className="w-10 h-10 text-accent mb-4 border-accent border-t-transparent animate-spin" />
                <span className="font-bold text-accent text-sm mb-1 tracking-wide uppercase">Scan en cours de traitement</span>
                
                {/* Barre de chargement / Progress Bar */}
                <div className="w-full max-w-[260px] bg-border2 h-2 rounded-full overflow-hidden mt-3 mb-1 relative border border-border">
                  <div className="bg-gradient-to-r from-accent to-accent2 h-full rounded-full absolute top-0 left-0 animate-progress-slide" />
                </div>
                
                <div className="mt-4 px-4 py-2 bg-surface/50 border border-border rounded-lg max-w-full">
                  <p className="text-[11px] font-mono text-text2 truncate max-w-[260px] cursor-help" title={scanStatus?.progress}>
                    {scanStatus?.progress || "Initialisation..."}
                  </p>
                </div>

                <div className="mt-4 flex items-baseline gap-1 bg-accent/5 px-3 py-1 rounded-full border border-accent/10">
                  <span className="text-[10px] text-text3 uppercase font-bold tracking-wider">Fichiers trouvés :</span>
                  <span className="text-sm font-black text-accent font-mono">
                    {scanStatus?.scanned_files?.toLocaleString('fr-FR') || 0}
                  </span>
                </div>
              </div>
            ) : (
              <form onSubmit={handleStartScan} className="flex flex-col gap-4">
                <div>
                  <label className="block text-[0.75rem] font-bold text-text3 uppercase tracking-wider mb-1.5">
                    Chemin absolu du dossier
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="Ex: C:/Users/MonUser/Documents"
                    value={scanPath}
                    onChange={(e) => setScanPath(e.target.value)}
                    className="w-full bg-bg text-text text-sm border border-border2 rounded-lg px-3 py-2 outline-none focus:border-accent transition-colors"
                  />
                  <span className="text-[10px] text-text3 mt-1 block">
                    ⚠️ Utilisez des slashs `/` et non des antislashs `\` dans les chemins.
                  </span>
                </div>

                <div>
                  <label className="block text-[0.75rem] font-bold text-text3 uppercase tracking-wider mb-1.5">
                    Label de la Source
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="Ex: DOSSIER_PARTAGE"
                    value={scanLabel}
                    onChange={(e) => setScanLabel(e.target.value)}
                    list="used-nas-labels"
                    className="w-full bg-bg text-text text-sm border border-border2 rounded-lg px-3 py-2 outline-none focus:border-accent transition-colors"
                  />
                  <datalist id="used-nas-labels">
                    {sources?.map(s => <option key={s} value={s} />)}
                  </datalist>
                  
                  {sources && sources.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5 items-center">
                      <span className="text-[10px] text-text3 uppercase tracking-wider">Réutiliser :</span>
                      {sources.map(s => (
                        <button
                          key={s}
                          type="button"
                          onClick={() => setScanLabel(s)}
                          className="text-[10px] px-2 py-0.5 rounded-full border border-border2 hover:border-accent hover:text-accent hover:bg-accent/5 transition-all bg-bg/50 text-text2 font-semibold"
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-2 mt-2">
                  <input
                    type="checkbox"
                    id="recreate_index"
                    checked={recreateIndex}
                    onChange={(e) => setRecreateIndex(e.target.checked)}
                    className="accent-accent w-4 h-4 cursor-pointer"
                  />
                  <label htmlFor="recreate_index" className="text-xs text-text2 select-none cursor-pointer">
                    Forcer un scan complet (re-scanner tous les fichiers existants)
                  </label>
                </div>

                <button
                  type="submit"
                  disabled={isStarting || !scanPath || !scanLabel}
                  className="mt-4 bg-gradient-to-br from-accent to-accent2 text-white font-bold py-2.5 rounded-lg border border-[rgba(255,255,255,0.15)] shadow-custom hover:opacity-90 disabled:opacity-40 transition-all flex items-center justify-center gap-2"
                >
                  {isStarting ? <Spinner className="w-4 h-4 border-white border-t-transparent" /> : <>Déclencher le scan</>}
                </button>
              </form>
            )}
          </div>

          {scanMessage && (
            <div className={`mt-4 p-3 rounded-lg border flex gap-2 text-xs leading-snug animate-in fade-in duration-200 ${scanMessage.type === 'success' ? 'bg-success/10 border-success/20 text-success' : 'bg-danger/10 border-danger/20 text-danger'}`}>
              {scanMessage.type === 'success' ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
              <span>{scanMessage.text}</span>
            </div>
          )}

          {!isScanning && scanStatus?.status === 'error' && (
            <div className="mt-4 p-3 rounded-lg bg-danger/10 border border-danger/20 text-danger text-xs flex gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-danger" />
              <div>
                <span className="font-bold block mb-0.5">Le dernier scan a échoué :</span>
                <span>{scanStatus.error || scanStatus.progress}</span>
              </div>
            </div>
          )}

          {!isScanning && scanStatus?.last_run && (
            <div className="mt-6 pt-4 border-t border-border flex items-center justify-between text-xs text-text3">
              <span>Dernier scan réussi :</span>
              <span className="font-bold">{new Date(scanStatus.last_run).toLocaleString('fr-FR')}</span>
            </div>
          )}
        </div>

        {/* Section Import CSV */}
        <div className="bg-surface border border-border rounded-xl p-6 shadow-custom flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-4">
              <div className="w-8 h-8 rounded-lg bg-[rgba(244,63,94,0.15)] flex items-center justify-center text-danger">
                <Upload className="w-4 h-4" />
              </div>
              <h3 className="font-bold text-lg text-text">Importer des métadonnées CSV</h3>
            </div>

            <p className="text-xs text-text3 mb-6">
              Injectez des fichiers indexés depuis un fichier CSV. Utile pour importer des inventaires générés en externe.
            </p>

            <form onSubmit={handleImportCSV} className="flex flex-col gap-5">
              <div className="border-2 border-dashed border-border2 hover:border-accent/40 rounded-xl p-6 flex flex-col items-center justify-center text-center cursor-pointer transition-colors relative">
                <input
                  type="file"
                  accept=".csv"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  className="absolute inset-0 opacity-0 cursor-pointer"
                />
                <FileText className={`w-10 h-10 mb-3 ${selectedFile ? 'text-accent' : 'text-text3'}`} />
                {selectedFile ? (
                  <div>
                    <span className="font-bold text-sm text-text block max-w-[250px] truncate">{selectedFile.name}</span>
                    <span className="text-xs text-text3 block mt-0.5">{(selectedFile.size / 1024).toFixed(1)} Ko</span>
                  </div>
                ) : (
                  <div>
                    <span className="font-bold text-sm text-text block">Sélectionner un fichier CSV</span>
                    <span className="text-xs text-text3 block mt-1">Glissez-déposez ou cliquez pour parcourir</span>
                  </div>
                )}
              </div>

              <div className="bg-bg3 rounded-lg p-3 text-[11px] text-text3 border border-border leading-relaxed">
                <span className="font-bold text-text2 block mb-1">Structure requise du CSV :</span>
                Colonnes obligatoires : <code className="text-accent">nom_fichier</code>, <code className="text-accent">chemin_complet</code>, <code className="text-accent">taille</code>, <code className="text-accent">nas_origine</code>.
                <br />
                Optionnel : <code className="text-text2">extension</code>, <code className="text-text2">date_modification</code>, <code className="text-text2">proprietaire</code>, <code className="text-text2">tags</code> (séparés par des virgules).
              </div>

              <button
                type="submit"
                disabled={isUploading || !selectedFile}
                className="bg-bg text-text2 font-bold py-2.5 rounded-lg border border-border hover:bg-surface2 hover:text-text disabled:opacity-40 disabled:hover:bg-bg disabled:hover:text-text2 transition-all flex items-center justify-center gap-2"
              >
                {isUploading ? <Spinner className="w-4 h-4 border-text2 border-t-transparent" /> : <>Téléverser le CSV</>}
              </button>
            </form>
          </div>

          {importMessage && (
            <div className={`mt-5 p-3 rounded-lg border flex gap-2 text-xs leading-snug animate-in fade-in duration-200 ${importMessage.type === 'success' ? 'bg-success/10 border-success/20 text-success' : 'bg-danger/10 border-danger/20 text-danger'}`}>
              {importMessage.type === 'success' ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
              <span>{importMessage.text}</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
