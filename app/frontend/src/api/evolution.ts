import client from './client';

export interface AgePoint {
  date: string;
  count: number;
  size: number;
}

export interface AgeDistributionResponse {
  modifications: AgePoint[];
  creations: AgePoint[];
}

export const fetchEvolution = async (): Promise<any[]> => {
  const { data } = await client.get('/evolution');
  return data.snapshots || [];
};

export const fetchAgeDistribution = async (): Promise<AgeDistributionResponse> => {
  const { data } = await client.get('/stats/age-distribution');
  return data;
};
