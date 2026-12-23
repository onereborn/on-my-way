"use client";

import { useCallback, useState } from "react";
import { formatDate, toDay } from "../../format";
import MonthGrid from "../../MonthGrid";
import { usePlan } from "../../PlanProvider";
import ProfilePicture from "../../ProfilePicture";
import { listFriendsEvents, type FriendsEvent, type Person } from "../../requests";
import { useFormatTime } from "../../settings";
import { useLoad } from "../../useLoad";
import { useNow } from "../../useNow";

// A friend's picture, username and calendar.
export default function FriendProfile({ username }: { username: string }) {
  const { plan, error } = usePlan();
  const friend = plan?.people.friends.find(
    (person) => person.username.toLowerCase() === username.toLowerCase(),
  );

  if (!friend) {
    return (
      <p className="px-4 py-10">
        {plan ? "You can only see the calendars of your friends." : (error ?? "Loading...")}
      </p>
    );
  }
  return (
    <>
      <div className="flex items-center gap-4 border-b border-line px-4 py-6">
        <ProfilePicture {...friend} className="size-16 text-4xl" />
        <h1 className="min-w-0 text-3xl wrap-anywhere">{friend.username}</h1>
      </div>
      <FriendCalendar friend={friend} />
    </>
  );
}

function FriendCalendar({ friend }: { friend: Person }) {
  // The friends list reloads every minute, and this reloads with it.
  const load = useCallback(() => listFriendsEvents(friend.username), [friend]);
  const { value: events, error: loadError } = useLoad(load);
  const { error = loadError, refresh } = usePlan();
  const [picked, setPicked] = useState<string>(); // a day, like "2027-01-08"
  const now = useNow();
  if (!now) return null;

  const day = picked ?? toDay(now);
  const dayEvents = events?.filter((event) => event.start.startsWith(day));

  return (
    <>
      {error && (
        <p role="alert" className="border-b border-line p-4">
          {error}{" "}
          <button onClick={refresh} className="underline">
            Try again
          </button>
        </p>
      )}
      <div className="flex flex-1 flex-col md:flex-row">
        <section
          aria-label="Calendar"
          className="border-line p-4 pt-5 max-md:border-b md:w-[64%] md:border-r md:pt-7 lg:pr-12"
        >
          <MonthGrid events={events ?? []} today={now} picked={day} onPick={setPicked} />
        </section>
        <section className="px-4 py-6 md:w-[36%] md:pr-8 md:pl-10">
          <h2 className="text-[1.625rem]/9">{formatDate(`${day}T00:00`)}</h2>
          {!events && !error && <p className="mt-2 text-quiet">Loading...</p>}
          {dayEvents?.length === 0 && <p className="mt-2 text-quiet">Nothing on this day.</p>}
          {dayEvents && dayEvents.length > 0 && (
            <ul className="mt-2 space-y-6">
              {dayEvents.map((event) => (
                <FriendsEventRow key={event.id} event={event} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}

function FriendsEventRow({ event: { title, place, start, end, shared } }: { event: FriendsEvent }) {
  const formatTime = useFormatTime();
  const endsLater = end && end.slice(0, 10) !== start.slice(0, 10);

  return (
    <li className="flex justify-between gap-4">
      <div className="wrap-anywhere">
        <h3 className="text-xl">{title}</h3>
        {place && <p className="text-quiet">{place}</p>}
      </div>
      <div className="shrink-0 text-right">
        <p className="text-xl">
          {/* Nobody knows how long a busy time with no end lasts. */}
          {!shared && !end && "from "}
          {formatTime(start)}
        </p>
        {end && (
          <p className="text-quiet">
            to {endsLater && `${formatDate(end)}, `}
            {formatTime(end)}
          </p>
        )}
      </div>
    </li>
  );
}
