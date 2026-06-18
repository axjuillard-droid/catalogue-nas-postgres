import client from './client';
import { FileRecord } from '../types';

export const fetchHeaviest = async (n: number, source: string): Promise<FileRecord[]> => {
  const { data } = await client.get('/heaviest', { params: { n, source } });
  return data.results || [];
};
