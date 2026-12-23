"use client";

import { useState } from "react";
import Choices from "./Choices";
import { formatDate } from "./format";
import FriendTicks from "./FriendTicks";
import MinutesField from "./MinutesField";
import PlaceSearch from "./PlaceSearch";
import {
  addEvent,
  errorMessage,
  listSelectedFriends,
  saveSelectedFriends,
  updateEvent,
  type NewEvent,
  type Place,
  type SavedEvent,
  type SharedWith,
} from "./requests";
import { useFormatTime } from "./settings";
import TravelTime from "./TravelTime";
import { useInviting } from "./useGuests";
import { useLoad } from "./useLoad";

const field = "block h-11 w-full border border-field px-2";

const sharing: { value: SharedWith; label: string }[] = [
  { value: "nobody", label: "Private" },
  { value: "friends", label: "Friends only" },
  { value: "selected", label: "Selected friends" },
];

// What a new event starts with.
export type Draft = {
  day?: string; // like "2027-01-08"
  time?: string; // like "09:00"
  minutes?: number;
  invited?: string[]; // usernames
};

export default function EventForm({
  event,
  draft = {},
  onSaved,
  onClose,
}: {
  event?: SavedEvent; // the one being edited, if any
  draft?: Draft;
  onSaved?: (event: SavedEvent) => void;
  onClose: () => void;
}) {
  const [saved, setSaved] = useState(event);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();
  const [date, setDate] = useState(event?.start.slice(0, 10) ?? draft.day ?? "");
  const [start, setStart] = useState(event?.start.slice(11) ?? draft.time ?? "");
  // How long it lasts. 0 means it has no end time.
  const [minutes, setMinutes] = useState(
    event ? (event.end ? minutesBetween(event.start, event.end) : 0) : (draft.minutes ?? 60),
  );
  const [place, setPlace] = useState(event?.place ?? "");
  const [pin, setPin] = useState<Place | undefined>(
    event?.lat !== undefined && event.lng !== undefined
      ? { name: event.place, lat: event.lat, lng: event.lng }
      : undefined,
  );
  const [sharedWith, setSharedWith] = useState<SharedWith>(event?.sharedWith ?? "nobody");
  const group = useLoad(sharedWith === "selected" ? listSelectedFriends : undefined);
  const [newGroup, setNewGroup] = useState<string[]>(); // missing until it's changed
  const inviting = useInviting(event, draft.invited);
  // Typing a different place means the old spot on the map no longer fits.
  const onMap = pin !== undefined && pin.name === place.trim();
  const formatTime = useFormatTime();
  const startsAt = date && start ? `${date}T${start}` : undefined;
  const end = startsAt && minutes > 0 ? addMinutes(startsAt, minutes) : undefined;

  async function save(form: HTMLFormElement) {
    const data = new FormData(form);
    const text = (name: string) => String(data.get(name)).trim();

    const details: NewEvent = {
      title: text("title"),
      place: text("place"),
      lat: onMap ? pin.lat : undefined,
      lng: onMap ? pin.lng : undefined,
      start: `${date}T${start}`,
      end,
      // The map works this out now. Older events keep the minutes typed in for them,
      // for when there is no way to be found, unless they move somewhere else.
      travelMinutes: event?.place === text("place") ? event.travelMinutes : 0,
      readyMinutes: event?.readyMinutes ?? 0, // not in the form, so left as it was
      sharedWith,
    };

    setSaving(true);
    setError(undefined);
    try {
      // The group goes first, so nobody who was just unticked gets to see the event.
      if (sharedWith === "selected" && newGroup) await saveSelectedFriends(newGroup);
      const result = await (saved ? updateEvent(saved.id, details) : addEvent(details));
      // If the invites fail, trying again mustn't add the event twice.
      setSaved(result);
      await inviting.save(result.id);
      onSaved?.(result);
      onClose();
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
        <input
          name="title"
          defaultValue={event?.title}
          required
          pattern=".*\S.*"
          title="Give it a name"
          maxLength={200}
          className={field}
        />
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
        <TravelTime
          to={onMap ? pin : undefined}
          arriveBy={startsAt}
        />
      </div>
      <label className="col-span-2">
        Date
        <input
          name="date"
          type="date"
          min="2000-01-01"
          max="2099-12-31"
          value={date}
          onChange={(change) => setDate(change.target.value)}
          required
          className={field}
        />
      </label>
      <label className="max-sm:col-span-2">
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
      <div className="max-sm:col-span-2">
        <label htmlFor="minutes">How long does it last</label>
        <MinutesField id="minutes" minutes={minutes} onChange={setMinutes} />
        <p className="text-sm text-quiet">
          {minutes === 0 && "No end time"}
          {end && `Ends at ${formatTime(end)}`}
          {end && !end.startsWith(date) && ` on ${formatDate(end)}`}
        </p>
      </div>
      <div className="col-span-2">
        <p>Who can see it</p>
        <Choices
          label="Who can see it"
          options={sharing}
          value={sharedWith}
          onChange={setSharedWith}
          className="*:h-auto *:min-h-11 *:flex-1 *:px-1 *:leading-5"
        />
        {sharedWith !== "selected" && (
          <p className="mt-1 text-sm text-quiet">
            {sharedWith === "nobody"
              ? "Your friends only see that you're busy."
              : "All your friends can see what it is."}
          </p>
        )}
      </div>
      {sharedWith === "selected" && (
        <div className="col-span-2">
          <FriendTicks
            label="Your selected friends"
            hint="They can see what it is, and your other friends only see that you're busy. It's the same group for every event."
            ticked={newGroup ?? group.value?.map((friend) => friend.username)}
            error={group.error}
            onChange={setNewGroup}
          />
        </div>
      )}
      <div className="col-span-2">
        <FriendTicks
          label="Invite friends"
          hint="Anyone you invite can see what it is, even if it's private."
          {...inviting.ticks}
        />
      </div>
      {error && (
        <p role="alert" className="col-span-2">
          {error}
        </p>
      )}
      <button disabled={saving} className="h-12 bg-ink text-paper">
        {saving ? "Saving..." : "Save event"}
      </button>
      <button type="button" onClick={onClose} className="h-12 border border-edge">
        Cancel
      </button>
    </form>
  );
}

// The "Z" stops the clocks changing from adding or losing an hour, the same as in Python.
function addMinutes(time: string, minutes: number) {
  return new Date(Date.parse(`${time}Z`) + minutes * 60_000).toISOString().slice(0, 16);
}

function minutesBetween(start: string, end: string) {
  return (Date.parse(`${end}Z`) - Date.parse(`${start}Z`)) / 60_000;
}
