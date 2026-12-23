"use client";

import { usePlan } from "./PlanProvider";
import ProfilePicture from "./ProfilePicture";

// Your friends, each with a box to tick. The boxes are there but can't be ticked while
// they load, so the window doesn't change size under someone's mouse.
export default function FriendTicks({
  label,
  hint,
  ticked,
  error,
  onChange,
  notes = {},
}: {
  label: string;
  hint: string;
  ticked?: string[]; // usernames, and missing until they have loaded
  error?: string; // why they couldn't be loaded
  onChange: (ticked: string[]) => void;
  notes?: Record<string, string>; // what to say next to someone's username
}) {
  const friends = usePlan().plan?.people.friends;

  return (
    <fieldset disabled={!ticked} className="min-w-0">
      <legend>{label}</legend>
      <p className="text-sm text-quiet">{hint}</p>
      {error && (
        <p role="alert" className="mt-2">
          {error}
        </p>
      )}
      {!friends && <p className="mt-2 text-quiet">Loading...</p>}
      {friends?.length === 0 && (
        <p className="mt-2">Add a friend first, with Friends at the top of the page.</p>
      )}
      {friends && friends.length > 0 && (
        <ul className="mt-2 max-h-60 overflow-y-auto border border-field px-3 py-1">
          {friends.map(({ username, picture }) => (
            <li key={username}>
              <label className="flex min-h-12 items-center gap-3 not-has-disabled:cursor-pointer">
                <input
                  type="checkbox"
                  checked={ticked?.includes(username) ?? false}
                  onChange={({ target }) => {
                    const others = ticked?.filter((name) => name !== username) ?? [];
                    onChange(target.checked ? [...others, username] : others);
                  }}
                  className="size-5 shrink-0 accent-mark"
                />
                <ProfilePicture picture={picture} username={username} className="size-8 text-lg" />
                <span className="min-w-0 flex-1 break-words">{username}</span>
                {notes[username] && (
                  <span className="shrink-0 text-sm text-quiet">{notes[username]}</span>
                )}
              </label>
            </li>
          ))}
        </ul>
      )}
    </fieldset>
  );
}
