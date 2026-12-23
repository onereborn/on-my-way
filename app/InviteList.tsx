"use client";

import { formatDate } from "./format";
import GuestNames from "./GuestNames";
import InviteAnswer from "./InviteAnswer";
import ProfilePicture from "./ProfilePicture";
import type { Invite } from "./requests";
import { useFormatTime } from "./settings";
import { useGuests } from "./useGuests";

// The invites waiting for an answer.
export default function InviteList({ invites }: { invites: Invite[] }) {
  return (
    <ul className="mt-3 space-y-6">
      {invites.map((invite) => (
        <InviteRow key={invite.event.id} invite={invite} />
      ))}
    </ul>
  );
}

function InviteRow({ invite }: { invite: Invite }) {
  const { host, event } = invite;
  const formatTime = useFormatTime();
  const { guests = [] } = useGuests(event);

  return (
    <li>
      <div className="flex gap-3">
        <ProfilePicture {...host} className="size-9 text-xl" />
        <div className="min-w-0 flex-1 wrap-anywhere">
          <p className="text-quiet">{host.username} invited you to</p>
          <h3 className="text-xl">{event.title}</h3>
          <p className="text-quiet">{event.place}</p>
          <p>
            {formatDate(event.start)}, {formatTime(event.start)}
            {event.end && ` to ${formatTime(event.end)}`}
          </p>
          <GuestNames guests={guests.filter((guest) => guest.status !== "you")} />
        </div>
      </div>
      <InviteAnswer invite={invite} />
    </li>
  );
}
