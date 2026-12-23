"use client";

import { formatDate } from "./format";
import InviteAnswer from "./InviteAnswer";
import ProfilePicture from "./ProfilePicture";
import type { Invite } from "./requests";
import { useFormatTime } from "./settings";

// The invites waiting for an answer.
export default function InviteList({ invites }: { invites: Invite[] }) {
  const formatTime = useFormatTime();

  return (
    <ul className="mt-3 space-y-6">
      {invites.map((invite) => {
        const { host, event } = invite;
        return (
          <li key={event.id}>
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
              </div>
            </div>
            <InviteAnswer invite={invite} />
          </li>
        );
      })}
    </ul>
  );
}
