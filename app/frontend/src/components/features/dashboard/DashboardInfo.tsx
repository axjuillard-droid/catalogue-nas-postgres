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
      
      {data.latest_file && (
        <div className="bg-surface border border-border rounded-xl p-4 px-5 flex items-center gap-4 mb-7">
          <Clock className="w-7 h-7 text-text3" />
          <div className="flex-1 min-w-0">
            <div className="font-semibold truncate">
              {data.latest_file.nom_fichier || '—'}
            </div>
            <div className="text-xs text-text3 mt-0.5">
              Dernier fichier modifié · {fmtDate(data.latest_file.date_modification)} · {data.latest_file.nas_origine || '?'}
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ExtensionChart data={data.top_extensions} />
        <NasDistribution data={data.by_nas} />
      </div>
    </div>
  );
};
