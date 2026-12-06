import { useCallback, useEffect, useState } from 'react';
import { api } from './api.js';

/**
 * Load one API resource and keep local state in sync after mutations.
 * Pass a null path to keep the resource idle.
 */
export function useResource(path, initial = null) {
  const [data, setData] = useState(initial);
  const [loading, setLoading] = useState(Boolean(path));
  const [error, setError] = useState('');

  const load = useCallback(
    async (options = {}) => {
      if (!path) {
        setLoading(false);
        return null;
      }
      const quiet = options.quiet === true;
      if (!quiet) setLoading(true);
      setError('');
      try {
        const result = await api(path);
        setData(result);
        return result;
      } catch (err) {
        setError(err.message || 'Something went wrong.');
        return null;
      } finally {
        if (!quiet) setLoading(false);
      }
    },
    [path]
  );

  useEffect(() => {
    load();
  }, [load]);

  return { data, setData, loading, error, setError, reload: load };
}

export function useMediaQuery(query) {
  const [matches, setMatches] = useState(() =>
    typeof window === 'undefined' ? false : window.matchMedia(query).matches
  );

  useEffect(() => {
    const media = window.matchMedia(query);
    function onChange(event) {
      setMatches(event.matches);
    }
    setMatches(media.matches);
    media.addEventListener?.('change', onChange);
    return () => media.removeEventListener?.('change', onChange);
  }, [query]);

  return matches;
}

export function useNow(intervalMs = 60_000) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), intervalMs);
    return () => window.clearInterval(id);
  }, [intervalMs]);
  return now;
}
