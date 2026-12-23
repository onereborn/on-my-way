import { useSyncExternalStore } from "react";
import { getMe, removeHome, saveHome, type Place, type User } from "./requests";
import { saveSettings, useSettings } from "./settings";

// Who is logged in, shared by the whole website.
// Null when logged out, and undefined until the backend has told us.
let account: User | null | undefined;
let asked = false;
const listeners = new Set<() => void>();

export function setAccount(next: User | null) {
  account = next;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  if (!asked) {
    asked = true;
    getMe().then(
      (user) => account === undefined && setAccount(user), // unless they just logged in
      () => (asked = false), // the backend is off, so ask again later
    );
  }
  return () => {
    listeners.delete(listener);
  };
}

export function useAccount() {
  return useSyncExternalStore(
    subscribe,
    () => account,
    () => undefined,
  );
}

// Where trips usually start: from their account, or else from this browser.
export function useStartPlace(): Place | undefined {
  const { startPlace } = useSettings();
  return useAccount()?.home ?? startPlace;
}

// An account keeps its own place, so it's the same on every device they log in on.
// Leave out the place to clear it.
export async function saveStartPlace(place?: Place) {
  const user = account === undefined ? await getMe() : account;
  if (user && place) {
    setAccount(await saveHome(place));
  } else if (user) {
    await removeHome();
    setAccount({ ...user, home: null });
  }
  // Don't leave their address in the browser for the next person to see.
  saveSettings({ startPlace: user ? undefined : place });
}
