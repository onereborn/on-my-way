import { useSyncExternalStore } from "react";
import { formatTime, type Clock, type Distance } from "./format";
import type { Place, TravelMode } from "./requests";
import { createSaved } from "./saved";

// The colours themselves are in globals.css.
export const themes = ["blue", "green", "purple", "red", "orange", "black"] as const;

// As in "a 5 min walk".
export const ways: Record<TravelMode, string> = {
  walk: "walk",
  bike: "bike ride",
  drive: "drive",
};

export const travelModes: { value: TravelMode; label: string }[] = [
  { value: "walk", label: "Walk" },
  { value: "bike", label: "Bike" },
  { value: "drive", label: "Drive" },
];

export const looks = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "auto", label: "Auto" }, // the same as the phone or computer
] as const;

export type Settings = {
  theme: (typeof themes)[number];
  look: (typeof looks)[number]["value"]; // the backend can't keep this one yet
  startPlace?: Place; // where trips start when logged out (see account.ts)
  travel: TravelMode;
  alertMinutes: number; // how long before leaving the bell shows an alert
  clock: Clock;
  distance: Distance;
  weekStart: "sunday" | "monday";
  owner?: string; // the id of the account these came from
};

// The ones an account keeps, so they're the same on every device (see account.ts).
export type AccountSettings = Omit<Settings, "startPlace" | "owner" | "look">;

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
const settings = createSaved<Settings>(settingsKey, { ...usual, look: "light" });

export const useSettings = settings.useSaved;

export function saveSettings(change: Partial<Settings>) {
  settings.save({ ...settings.read(), ...change });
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
  const picked: Partial<Settings> = { ...settings.read() };
  delete picked.startPlace; // this has its own place in the account
  delete picked.owner;
  delete picked.look;
  const keys = Object.keys(usual) as (keyof AccountSettings)[];
  return keys.some((key) => picked[key] !== usual[key]) ? (picked as AccountSettings) : undefined;
}

const darkDevice = "(prefers-color-scheme: dark)";

// Puts the colours on the page. ThemeScript does the same before React starts.
export function applyTheme() {
  const { theme, look } = settings.read();
  const page = document.documentElement;
  page.dataset.theme = theme;
  page.toggleAttribute(
    "data-dark",
    look === "dark" || (look === "auto" && matchMedia(darkDevice).matches),
  );
}

export function useDark() {
  const { look } = useSettings();
  const deviceIsDark = useSyncExternalStore(
    subscribeToDevice,
    () => matchMedia(darkDevice).matches,
    () => false,
  );
  return look === "dark" || (look === "auto" && deviceIsDark);
}

function subscribeToDevice(listener: () => void) {
  const device = matchMedia(darkDevice);
  device.addEventListener("change", listener);
  return () => device.removeEventListener("change", listener);
}

// Writes times with the clock picked in Settings.
export function useFormatTime() {
  const { clock } = useSettings();
  return (localTime: string | Date) => formatTime(localTime, clock);
}
