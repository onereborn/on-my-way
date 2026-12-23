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
  startPlace?: Place; // where trips start until another place is chosen on the map
  travel: TravelMode;
  alertMinutes: number; // how long before leaving the bell shows an alert
  clock: Clock;
  distance: Distance;
  weekStart: "sunday" | "monday";
};

export const settingsKey = "omw-settings";

// The backend can't store settings yet, so they stay in the browser.
const settings = createSaved<Settings>(settingsKey, {
  theme: "blue",
  travel: "walk",
  alertMinutes: 10,
  clock: "12",
  distance: "km",
  weekStart: "sunday",
});

export const useSettings = settings.useSaved;

export function saveSettings(change: Partial<Settings>) {
  const next = { ...settings.read(), ...change };
  document.documentElement.dataset.theme = next.theme;
  settings.save(next);
}

export function applyTheme() {
  document.documentElement.dataset.theme = settings.read().theme;
}

// Writes times with the clock picked in Settings.
export function useFormatTime() {
  const { clock } = useSettings();
  return (localTime: string | Date) => formatTime(localTime, clock);
}
