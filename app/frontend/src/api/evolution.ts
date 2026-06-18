import client from './client';

export const fetchEvolution = async (): Promise<any[]> => {
  const { data } = await client.get('/evolution');
  return data.snapshots || [];
};
