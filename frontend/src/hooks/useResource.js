import { useCallback, useEffect, useState } from 'react';
export function useResource(load, identity = '') {
  const [version, setVersion] = useState(0);
  const [state, setState] = useState({ loading: true });
  const key = identity + ':' + version;
  useEffect(() => {
    const controller = new AbortController();
    setState({ loading: true, key });
    Promise.resolve().then(() => load(controller.signal)).then(data => {
      if (!controller.signal.aborted) setState({ data, key });
    }, error => {
      if (!controller.signal.aborted) setState({ error, key });
    });
    return () => controller.abort();
  }, [key, load]);
  const reload = useCallback(() => setVersion(n => n + 1), []);
  return { ...(state.key === key ? state : { loading: true }), reload };
}
