import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchSearch, fetchSources, fetchTagsList, updateTags } from '../api/search';
import { useSearchStore } from '../store/searchStore';

export const useSearch = () => {
  const params = useSearchStore((state) => {
    // extract just the parameters to pass to useQuery key
    const { setQuery, setFilters, setPage, toggleTag, reset, ...rest } = state;
    return rest;
  });

  return useQuery({
    queryKey: ['search', params],
    queryFn: () => fetchSearch(params),
    placeholderData: (previousData) => previousData // keepPreviousData effect
  });
};

export const useSources = () => {
  return useQuery({
    queryKey: ['sources'],
    queryFn: fetchSources,
    staleTime: 5 * 60 * 1000,
  });
};

export const useTagsList = () => {
  return useQuery({
    queryKey: ['tagsList'],
    queryFn: fetchTagsList,
  });
};

export const useUpdateTags = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ fileId, tags }: { fileId: string, tags: string[] }) => updateTags(fileId, tags),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['search'] });
      queryClient.invalidateQueries({ queryKey: ['tagsList'] });
    }
  });
};
