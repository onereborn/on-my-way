import { useSyncExternalStore } from "react";
import {
  getMe,
  removeHome,
  saveAccountSettings,
  saveHome,
  type Place,
  type User,
} from "./requests";
import { seenAlerts } from "./saved";
import {
  pickedSettings,
  replaceSettings,
  saveSettings,
  settingsOwner,
  useSettings,
  type AccountSettings,
} from "./settings";

// Who is logged in, shared by the whole website.
// Null when logged out, and undefined until PlanProvider has asked the backend.
let account: User | null | undefined;
const listeners = new Set<() => void>();

export function setAccount(next: User | null) {
  // Don't leave anything for the next person. This works even if the last one's log in
  // ran out while the website was closed.
  const owner = settingsOwner();
  if (owner && owner !== next?.id) {
    replaceSettings();
    seenAlerts.save({ keys: [] });
  }
  if (next && next.id !== account?.id) loadSettings(next);
  account = next;
  listeners.forEach((listener) => listener());
}

// Someone just logged in, or opened the website already logged in.
function loadSettings(user: User) {
  if (user.settings) return replaceSettings(user.settings, user.id);
  // Their account has none yet, so start it off with the ones picked here.
  const picked = pickedSettings();
  saveSettings({ owner: user.id });
  if (picked) sendSettings(picked).catch(() => {}); // it tries again next time
}

let lastSend: Promise<void> = Promise.resolve();

// One at a time, so the newest choice is always the one that's kept.
function sendSettings(change: Partial<AccountSettings>) {
  const send = lastSend.then(() => saveAccountSettings(change));
  lastSend = send.catch(() => {});
  return send;
}

// Uses the change straight away, then saves it to their account for other devices.
export async function changeSettings(change: Partial<AccountSettings>) {
  saveSettings(change);
  if (account) await sendSettings(change);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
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
