import { useMemo, useState } from "react";
import {
  listGuests,
  sendInvites,
  takeBackInvite,
  type Answer,
  type SavedEvent,
} from "./requests";
import { useLoad } from "./useLoad";

export const answerNames: Record<Answer, string> = {
  accepted: "Going",
  waiting: "No answer yet",
  declined: "Not going",
};

// Who is invited to an event, loaded again whenever the event is. An event that isn't
// saved yet has no guests.
export function useGuests(event?: Pick<SavedEvent, "id">) {
  const load = useMemo(() => (event ? () => listGuests(event.id) : undefined), [event]);
  const { value, error } = useLoad(load);
  return { guests: event ? value : [], error };
}

// The same, for changing who is invited. Leave out the event while it's still new. It can
// start with some friends already ticked.
export function useInviting(event?: SavedEvent, startWith?: string[]) {
  const { guests, error } = useGuests(event);
  const [ticked, setTicked] = useState(startWith); // missing until something is changed
  const before = guests?.map((guest) => guest.username);

  // Safe to run again if it stops halfway.
  async function save(eventId: string) {
    if (!ticked || !before) return;
    const added = ticked.filter((username) => !before.includes(username));
    if (added.length > 0) await sendInvites(eventId, added);
    for (const username of before) {
      if (!ticked.includes(username)) await takeBackInvite(eventId, username);
    }
  }

  return {
    ticks: {
      ticked: ticked ?? before,
      error,
      onChange: setTicked,
      notes: Object.fromEntries(
        guests?.map((guest) => [guest.username, answerNames[guest.answer]]) ?? [],
      ),
    },
    save,
  };
}
