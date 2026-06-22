import client from './client';

export interface ScanParams {
  path: string;
  label: string;
  recreate_index: boolean;
}

export interface ScanStatusResponse {
  status: 'idle' | 'running' | 'success' | 'error';
  progress: string;
  scanned_files: number;
  last_run: string | null;
  error: string | null;
}

export const runScan = async (params: ScanParams): Promise<{ ok: boolean; message: string }> => {
  const { data } = await client.post('/scan/run', params);
  return data;
};

export const fetchScanStatus = async (): Promise<ScanStatusResponse> => {
  const { data } = await client.get('/scan/status');
  return data;
};

export const importCSV = async (file: File): Promise<{ ok: boolean; imported_count: number }> => {
  const formData = new FormData();
  formData.append('file', file);
  const { data } = await client.post('/import/csv', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
    timeout: 60000, // Timeout long pour les gros CSV
  });
  return data;
};
