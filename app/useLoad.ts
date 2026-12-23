import { useEffect, useState } from "react";
import { errorMessage } from "./requests";

// Runs "load" straight away, and again each time it changes, so keep it the same with
// useCallback. Leave it out when there is nothing to load.
export function useLoad<T>(load?: () => Promise<T>) {
  const [value, setValue] = useState<T>();
  const [error, setError] = useState<string>();

  useEffect(() => {
    if (!load) return;
    let current = true;
    load().then(
      (loaded) => {
        if (!current) return;
        setValue(loaded);
        setError(undefined);
      },
      (reason) => current && setError(errorMessage(reason)),
    );
    return () => {
      current = false;
    };
  }, [load]);

  return { value, error };
}
