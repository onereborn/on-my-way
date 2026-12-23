"use client";

import { useRef, useState } from "react";
import { changeSettings, saveStartPlace, useAccount, useStartPlace } from "./account";
import Choices from "./Choices";
import Dialog from "./Dialog";
import PlaceSearch from "./PlaceSearch";
import { usePlan } from "./PlanProvider";
import { errorMessage, type Place } from "./requests";
import {
  looks,
  saveSettings,
  themes,
  travelModes,
  useSettings,
  type AccountSettings,
} from "./settings";

// Every change is used and saved straight away, so there is no Save button.
export default function SettingsDialog({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const settings = useSettings();
  const account = useAccount();
  const startPlace = useStartPlace();
  const { setFrom, setMode } = usePlan();
  const [typed, setTyped] = useState<string>(); // a starting place not picked yet
  const [error, setError] = useState<string>();
  const [saveError, setSaveError] = useState<string>();

  async function change(setting: Partial<AccountSettings>) {
    setSaveError(undefined);
    try {
      await changeSettings(setting);
    } catch (reason) {
      setSaveError(errorMessage(reason));
    }
  }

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
                onClick={() => change({ theme })}
                className={`size-11 bg-accent outline-offset-2 ${
                  theme === settings.theme ? "outline-2 outline-ink" : ""
                }`}
              />
            ))}
          </div>
          <Setting
            label="Light or dark"
            options={looks}
            value={settings.look}
            onChange={(look) => saveSettings({ look })}
          />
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
                  : "Trips start from here, unless you're somewhere else."}
            </p>
          </div>
          <Setting
            label="Usual way to travel"
            options={travelModes}
            value={settings.travel}
            onChange={(travel) => {
              change({ travel });
              setMode(undefined);
            }}
          />
        </Section>

        <Section title="Alerts">
          <Setting
            label="Alert me before I need to leave"
            options={[5, 10, 15, 30].map((value) => ({ value, label: `${value} min` }))}
            value={settings.alertMinutes}
            onChange={(alertMinutes) => change({ alertMinutes })}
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
            onChange={(clock) => change({ clock })}
          />
          <Setting
            label="Distance"
            options={[
              { value: "km", label: "Km" },
              { value: "miles", label: "Miles" },
            ]}
            value={settings.distance}
            onChange={(distance) => change({ distance })}
          />
          <Setting
            label="Week starts on"
            options={[
              { value: "sunday", label: "Sunday" },
              { value: "monday", label: "Monday" },
            ]}
            value={settings.weekStart}
            onChange={(weekStart) => change({ weekStart })}
          />
        </Section>

        {saveError && (
          <p role="alert">Not saved to your account, so only this device has it. {saveError}</p>
        )}
        <p className="text-sm text-quiet">
          {account
            ? "Saved to your account, so it's the same on every device you log in on. Light or dark is only for this device."
            : "Changes are saved on this device."}
        </p>
        <button type="button" onClick={() => dialog.current?.close()} className="h-12 w-full bg-ink text-paper">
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
  options: readonly { value: T; label: string }[];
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
