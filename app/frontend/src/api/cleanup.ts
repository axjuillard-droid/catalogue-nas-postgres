import client from './client';

export interface CleanupScanParams {
  years: number;
}

export const fetchCleanupScan = async (params: CleanupScanParams): Promise<any> => {
  const { data } = await client.post('/cleanup/scan', params);
  return data;
};

export const deleteCleanupFiles = async (paths: string[]): Promise<any> => {
  const { data } = await client.post('/cleanup/delete', { paths });
  return data;
};
