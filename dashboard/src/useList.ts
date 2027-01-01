import { useCallback, useEffect, useState } from "react";
import { fetchPage, type Page } from "./api";

const loaded = new Map<string, Page<unknown>>();
const loading = new Map<string, Promise<Page<unknown>>>();

/** Fetches the next page of a list once, however many components ask for it. */
function loadNext(path: string): Promise<Page<unknown>> {
  const running = loading.get(path);
  if (running) return running;
  const before = loaded.get(path);
  const request = fetchPage(path, before?.next)
    .then((page) => {
      const all = { ...page, items: [...(before?.items ?? []), ...page.items] };
      loaded.set(path, all);
      return all;
    })
    .finally(() => loading.delete(path));
  loading.set(path, request);
  return request;
}

export interface List<T> {
  /** Undefined until the first page is there. */
  items?: T[];
  total: number;
  error: string | null;
  hasMore: boolean;
  loadMore: () => void;
}

/** A Spotify list that grows page by page and is still there when you come back to it. */
export function useList<T>(path: string): List<T> {
  const [page, setPage] = useState(() => loaded.get(path) as Page<T> | undefined);
  const [error, setError] = useState<string | null>(null);

  const loadMore = useCallback(() => {
    setError(null);
    loadNext(path).then(
      (next) => setPage(next as Page<T>),
      (reason: Error) => setError(reason.message),
    );
  }, [path]);

  useEffect(() => {
    if (!loaded.has(path)) loadMore();
  }, [path, loadMore]);

  return { items: page?.items, total: page?.total ?? 0, error, hasMore: page?.next != null, loadMore };
}
