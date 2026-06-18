import client from './client';
import { SearchResult, SearchParams } from '../types';

export const fetchSearch = async (params: SearchParams): Promise<SearchResult> => {
  const { data } = await client.get('/search', { params });
  return data;
};

export const fetchSources = async (): Promise<string[]> => {
  const { data } = await client.get('/sources');
  return data.sources || [];
};

export const fetchTagsList = async (): Promise<string[]> => {
  const { data } = await client.get('/tags/list');
  return data.tags || [];
};

export const updateTags = async (fileId: string, tags: string[]): Promise<any> => {
  const { data } = await client.post('/tags', { file_id: fileId, tags });
  return data;
};
