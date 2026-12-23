"use client";

import { useRef, useState } from "react";
import { saveStartPlace, useAccount, useStartPlace } from "./account";
import Choices from "./Choices";
import Dialog from "./Dialog";
import PlaceSearch from "./PlaceSearch";
import { usePlan } from "./PlanProvider";
import { errorMessage, type Place } from "./requests";
import { saveSettings, themes, travelModes, useSettings } from "./settings";

// Every change is used and saved straight away, so there is no Save button.
export default function SettingsDialog({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const settings = useSettings();
  const account = useAccount();
  const startPlace = useStartPlace();
  const { setFrom, setMode } = usePlan();
  const [typed, setTyped] = useState<string>(); // a starting place not picked yet
  const [error, setError] = useState<string>();

  async function changeStartPlace(place?: Place) {
    setTyped(place?.name ?? "");
    setError(undefined);
    try {
      await saveStartPlace(place);
      if (!place) return;
      setTyped(undefined);
      setFrom(undefined); // use it on the map now
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  return (
    <Dialog ref={dialog} title="Settings" onClose={onClose}>
      <div className="mt-4 space-y-6">
        <Section title="Colour">
          <div role="group" aria-label="Colour" className="flex flex-wrap gap-3">
            {themes.map((theme) => (
              <button
                key={theme}
                type="button"
                data-theme={theme} // so each one shows its own colour
                aria-label={theme}
                aria-pressed={theme === settings.theme}
                title={theme}
                onClick={() => saveSettings({ theme })}
                className={`size-11 bg-accent outline-offset-2 ${
                  theme === settings.theme ? "outline-2 outline-ink" : ""
                }`}
              />
            ))}
          </div>
        </Section>

        <Section title="Getting there">
          <div>
            <label htmlFor="usual-start">Usual starting place</label>
            <PlaceSearch
              id="usual-start"
              text={typed ?? startPlace?.name ?? ""}
              onType={(text) => (text === "" ? changeStartPlace() : setTyped(text))}
              onPick={changeStartPlace}
            />
            {error && <p role="alert">{error}</p>}
            <p className="text-sm text-quiet">
              {!startPlace || typed
                ? "Search and pick a match, and the map will start from there."
                : account && !account.home
                  ? "Only saved on this device. Pick it again to keep it in your account."
                  : "The map starts from here."}
            </p>
          </div>
          <Setting
            label="Usual way to travel"
            options={travelModes}
            value={settings.travel}
            onChange={(travel) => {
              saveSettings({ travel });
              setMode(undefined);
            }}
          />
        </Section>

        <Section title="Alerts">
          <Setting
            label="Alert me before I need to leave"
            options={[5, 10, 15, 30].map((value) => ({ value, label: `${value} min` }))}
            value={settings.alertMinutes}
            onChange={(alertMinutes) => saveSettings({ alertMinutes })}
          />
        </Section>

        <Section title="Time and distance">
          <Setting
            label="Clock"
            options={[
              { value: "12", label: "12 hour" },
              { value: "24", label: "24 hour" },
            ]}
            value={settings.clock}
            onChange={(clock) => saveSettings({ clock })}
          />
          <Setting
            label="Distance"
            options={[
              { value: "km", label: "Km" },
              { value: "miles", label: "Miles" },
            ]}
            value={settings.distance}
            onChange={(distance) => saveSettings({ distance })}
          />
          <Setting
            label="Week starts on"
            options={[
              { value: "sunday", label: "Sunday" },
              { value: "monday", label: "Monday" },
            ]}
            value={settings.weekStart}
            onChange={(weekStart) => saveSettings({ weekStart })}
          />
        </Section>

        <p className="text-sm text-quiet">
          {account
            ? "The starting place you pick is saved to your account. Everything else stays on this device."
            : "Changes are saved on this device."}
        </p>
        <button type="button" onClick={() => dialog.current?.close()} className="h-12 w-full bg-ink text-white">
          Done
        </button>
      </div>
    </Dialog>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-4 border-t border-line pt-4">
      <h3 className="text-xl">{title}</h3>
      {children}
    </section>
  );
}

function Setting<T extends string | number>(props: {
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div>
      <p aria-hidden="true">{props.label}</p>
      <Choices {...props} className="*:flex-1 *:px-1" />
    </div>
  );
}
