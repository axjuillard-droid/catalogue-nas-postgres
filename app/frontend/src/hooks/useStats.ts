import { useQuery } from '@tanstack/react-query';
import { fetchStats } from '../api/stats';
import { StatsResponse } from '../types';

export const useStats = () => {
  return useQuery<StatsResponse, Error>({
    queryKey: ['stats'],
    queryFn: fetchStats,
    refetchInterval: 30000, // rafraichir toutes les 30s
  });
};
