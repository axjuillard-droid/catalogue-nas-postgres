import { useStats } from '../../../hooks/useStats';
import { Spinner } from '../../ui/Spinner';
import { StatsCards } from './StatsCards';
import { ExtensionChart } from './ExtensionChart';
import { NasDistribution } from './NasDistribution';
import { Clock } from 'lucide-react';

const fmtDate = (d?: string) => {
  if (!d) return '—';
  return new Date(d).toLocaleDateString('fr-FR', {
    day: '2-digit', month: 'short', year: 'numeric'
  });
};

export const DashboardInfo = () => {
  const { data, isLoading, error } = useStats();

  if (isLoading) {
    return (
      <div className="flex justify-center items-center h-64">
        <Spinner className="w-8 h-8" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="text-center p-16 text-text3">
        <div className="text-5xl mb-4">⚡</div>
        <h3 className="text-danger font-semibold text-base mb-2">Impossible de charger les statistiques</h3>
        <p className="text-sm max-w-[360px] mx-auto">{error?.message || 'Erreur inconnue'}</p>
      </div>
    );
  }

  return (
    <div className="animate-in fade-in duration-500">
      <StatsCards data={data} />
      
      <div className="grid grid-cols-1 md:grid-cols-12 gap-5 mb-7">
        <div className="md:col-span-8">
          {data.latest_file && (
            <div className="bg-surface border border-border rounded-xl p-4 px-5 flex items-center gap-4 h-full">
              <Clock className="w-8 h-8 text-text3 shrink-0" />
              <div className="flex-1 min-w-0">
                <span className="text-[0.7rem] text-accent font-bold uppercase tracking-wider block">Dernier fichier indexé</span>
                <div className="font-semibold truncate text-[0.95rem] mt-0.5" title={data.latest_file.nom_fichier}>
                  {data.latest_file.nom_fichier || '—'}
                </div>
                <div className="text-xs text-text3 mt-0.5">
                  Modifié le {fmtDate(data.latest_file.date_modification)} · Source : {data.latest_file.nas_origine || '?'}
                </div>
              </div>
            </div>
          )}
        </div>
        
        <div className="md:col-span-4">
          <div className="bg-surface border border-border rounded-xl p-4 px-5 flex items-center gap-4 h-full relative overflow-hidden group min-h-[82px]">
            <div className="flex-1 min-w-0 z-10">
              <span className="text-[0.7rem] text-accent2 font-bold uppercase tracking-wider block">Liaison PATSIMAR</span>
              <div className="font-bold text-[0.92rem] mt-0.5 text-text">CENTEX / Marine Nationale</div>
              <div className="text-[0.68rem] text-text3 mt-0.5">
                Exploration et diagnostic du catalogue de métadonnées.
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ExtensionChart data={data.top_extensions} />
        <NasDistribution data={data.by_nas} />
      </div>
    </div>
  );
};
