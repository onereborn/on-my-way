import { formatTime, type Clock, type Distance } from "./format";
import type { Place, TravelMode } from "./requests";
import { createSaved } from "./saved";

// The colours themselves are in globals.css.
export const themes = ["blue", "green", "purple", "red", "orange", "black"] as const;

export const travelModes: { value: TravelMode; label: string }[] = [
  { value: "walk", label: "Walk" },
  { value: "bike", label: "Bike" },
  { value: "drive", label: "Drive" },
];

export type Settings = {
  theme: (typeof themes)[number];
  startPlace?: Place; // where trips start when logged out (see account.ts)
  travel: TravelMode;
  alertMinutes: number; // how long before leaving the bell shows an alert
  clock: Clock;
  distance: Distance;
  weekStart: "sunday" | "monday";
  owner?: string; // the id of the account these came from
};

// The ones an account keeps, so they're the same on every device (see account.ts).
export type AccountSettings = Omit<Settings, "startPlace" | "owner">;

export const settingsKey = "omw-settings";

const usual: AccountSettings = {
  theme: "blue",
  travel: "walk",
  alertMinutes: 10,
  clock: "12",
  distance: "km",
  weekStart: "sunday",
};

// This browser remembers them too, for when nobody is logged in and so the page
// has the right colour straight away.
const settings = createSaved<Settings>(settingsKey, usual);

export const useSettings = settings.useSaved;

export function saveSettings(change: Partial<Settings>) {
  const next = { ...settings.read(), ...change };
  document.documentElement.dataset.theme = next.theme;
  settings.save(next);
}

// Swaps every setting for an account's, or for the usual ones.
export function replaceSettings(next: Partial<AccountSettings> = {}, owner?: string) {
  saveSettings({ ...usual, ...next, owner });
}

export function settingsOwner() {
  return settings.read().owner;
}

// The settings picked in this browser, or nothing if they are all the usual ones.
export function pickedSettings(): AccountSettings | undefined {
  const picked = { ...settings.read() };
  delete picked.startPlace; // this has its own place in the account
  delete picked.owner;
  const keys = Object.keys(usual) as (keyof AccountSettings)[];
  return keys.some((key) => picked[key] !== usual[key]) ? picked : undefined;
}

export function applyTheme() {
  document.documentElement.dataset.theme = settings.read().theme;
}

// Writes times with the clock picked in Settings.
export function useFormatTime() {
  const { clock } = useSettings();
  return (localTime: string | Date) => formatTime(localTime, clock);
}
