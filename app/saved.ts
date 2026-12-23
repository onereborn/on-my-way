import { useSyncExternalStore } from "react";

// Something remembered in this browser, on this device. The page is first drawn
// with the fallback, as the server can't see what a browser has saved.
export function createSaved<T extends object>(key: string, fallback: T) {
  let text: string | null = null;
  let value = fallback;
  const listeners = new Set<() => void>();

  function read(): T {
    try {
      const saved = localStorage.getItem(key);
      if (saved !== text) {
        text = saved;
        value = saved ? { ...fallback, ...JSON.parse(saved) } : fallback;
      }
    } catch {
      // Saving is blocked or the text is damaged, so use what we have.
    }
    return value;
  }

  function save(next: T) {
    value = next;
    try {
      const saving = JSON.stringify(next);
      localStorage.setItem(key, saving);
      text = saving;
    } catch {
      // It still works until the page is closed.
    }
    listeners.forEach((listener) => listener());
  }

  function subscribe(listener: () => void) {
    listeners.add(listener);
    window.addEventListener("storage", listener); // changed in another tab
    return () => {
      listeners.delete(listener);
      window.removeEventListener("storage", listener);
    };
  }

  function useSaved() {
    return useSyncExternalStore(subscribe, read, () => fallback);
  }

  return { read, save, useSaved };
}

// The alerts the bell has already shown (see useAlerts.ts).
export const seenAlerts = createSaved<{ keys: string[] }>("omw-seen-alerts", { keys: [] });
