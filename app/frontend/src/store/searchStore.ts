import { create } from 'zustand';
import { SearchParams } from '../types';

interface SearchState extends SearchParams {
  setQuery: (q: string) => void;
  setFilters: (filters: Partial<SearchParams>) => void;
  setPage: (page: number) => void;
  toggleTag: (tag: string) => void;
  reset: () => void;
}

const initialState: SearchParams = {
  q: '',
  source: '',
  ext: '',
  empty: false,
  tags: [],
  sort: 'date_modification',
  order: 'desc',
  from: 0,
  size: 20,
  date_mode: '',
  date_start: '',
  date_end: ''
};

export const useSearchStore = create<SearchState>((set) => ({
  ...initialState,
  setQuery: (q) => set({ q, from: 0 }),
  setFilters: (filters) => set((state) => ({ ...state, ...filters, from: 0 })),
  setPage: (page) => set((state) => ({ from: page * (state.size || 20) })),
  toggleTag: (tag) => set((state) => {
    const tags = state.tags || [];
    if (tags.includes(tag)) {
      return { tags: tags.filter(t => t !== tag), from: 0 };
    }
    return { tags: [...tags, tag], from: 0 };
  }),
  reset: () => set(initialState)
}));
