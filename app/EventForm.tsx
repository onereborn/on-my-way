"use client";

import { useState } from "react";
import { toDay } from "./format";
import MinutesField from "./MinutesField";
import PlaceSearch from "./PlaceSearch";
import {
  addEvent,
  errorMessage,
  updateEvent,
  type NewEvent,
  type Place,
  type SavedEvent,
} from "./requests";

const field = "block h-11 w-full border border-neutral-400 px-2";

export default function EventForm({
  event,
  day,
  onCancel,
  onSaved,
}: {
  event?: SavedEvent; // the one being edited, if any
  day?: string; // the date to start with for a new event, like "2027-01-08"
  onCancel: () => void;
  onSaved: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();
  const [start, setStart] = useState(event?.start.slice(11) ?? "");
  const [end, setEnd] = useState(event?.end?.slice(11) ?? "");
  const [place, setPlace] = useState(event?.place ?? "");
  const [pin, setPin] = useState<Place | undefined>(
    event?.lat !== undefined && event.lng !== undefined
      ? { name: event.place, lat: event.lat, lng: event.lng }
      : undefined,
  );
  // Typing a different place means the old spot on the map no longer fits.
  const onMap = pin !== undefined && pin.name === place.trim();
  // Ending before it starts means it runs past midnight.
  const endsNextDay = start !== "" && end !== "" && end < start;

  async function save(form: HTMLFormElement) {
    const data = new FormData(form);
    const text = (name: string) => String(data.get(name)).trim();

    const date = text("date");
    const endDate = endsNextDay ? dayAfter(date) : date;
    const details: NewEvent = {
      title: text("title"),
      place: text("place"),
      lat: onMap ? pin.lat : undefined,
      lng: onMap ? pin.lng : undefined,
      start: `${date}T${start}`,
      end: end ? `${endDate}T${end}` : undefined,
      travelMinutes: Number(text("travelMinutes")),
      readyMinutes: event?.readyMinutes ?? 0, // not in the form, so left as it was
    };
    // Python replaces the whole event, so keep what this form can't show:
    // an end more than a day later.
    if (event && event.start === details.start && event.end?.slice(11) === end) {
      details.end = event.end;
    }

    setSaving(true);
    setError(undefined);
    try {
      await (event ? updateEvent(event.id, details) : addEvent(details));
      onSaved();
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      className="mt-4 grid grid-cols-2 gap-4"
      onSubmit={(submit) => {
        submit.preventDefault();
        save(submit.currentTarget);
      }}
    >
      <label className="col-span-2">
        What
        <input name="title" defaultValue={event?.title} required className={field} />
      </label>
      <div className="col-span-2">
        <label htmlFor="place">Where</label>
        <PlaceSearch
          id="place"
          name="place"
          text={place}
          required
          onType={setPlace}
          onPick={(picked) => {
            setPlace(picked.name);
            setPin(picked);
          }}
        />
        <p className="text-sm text-quiet">
          {onMap
            ? "This place is on the map."
            : "To put it on the map, search and pick a match."}
        </p>
      </div>
      <label className="col-span-2">
        Date
        <input
          name="date"
          type="date"
          defaultValue={event?.start.slice(0, 10) ?? day}
          required
          className={field}
        />
      </label>
      <label>
        Start time
        <input
          name="start"
          type="time"
          value={start}
          onChange={(change) => setStart(change.target.value)}
          required
          className={field}
        />
      </label>
      <label>
        End time (optional)
        <input
          name="end"
          type="time"
          value={end}
          onChange={(change) => setEnd(change.target.value)}
          className={field}
        />
        {endsNextDay && <span className="text-sm text-quiet">Ends the next day</span>}
      </label>
      <div className="col-span-2">
        <MinutesField
          label="Travel time"
          name="travelMinutes"
          defaultMinutes={event?.travelMinutes ?? 0}
        />
      </div>
      {error && (
        <p role="alert" className="col-span-2">
          {error}
        </p>
      )}
      <button disabled={saving} className="h-12 bg-ink text-white">
        {saving ? "Saving..." : "Save event"}
      </button>
      <button type="button" onClick={onCancel} className="h-12 border border-[#767676]">
        Cancel
      </button>
    </form>
  );
}

function dayAfter(day: string) {
  const date = new Date(`${day}T00:00`);
  date.setDate(date.getDate() + 1);
  return toDay(date);
}
