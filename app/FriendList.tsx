"use client";

import { useEffect, useRef, useState } from "react";
import { useAccount } from "./account";
import PersonRow from "./PersonRow";
import { usePlan } from "./PlanProvider";
import {
  acceptFriend,
  addFriend,
  errorMessage,
  findPerson,
  removeFriend,
  type Person,
} from "./requests";

// What a search says about someone you can't add.
const answers = {
  friends: "Already friends",
  sent: "Already asked",
  received: "Asked you already",
  you: "That's you",
};

// What the Friends icon opens: requests, a search to add someone, and your friends.
export default function FriendList() {
  const { plan, error: loadError, refresh } = usePlan();
  const loggedOut = useAccount() === null;
  const [name, setName] = useState("");
  const [found, setFound] = useState<Person>();
  const latest = useRef(0); // so only the newest search counts
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  // Opening it shows any request sent since the last reload.
  useEffect(() => {
    refresh();
  }, [refresh]);

  function clearSearch() {
    latest.current++;
    setFound(undefined);
    setError(undefined);
  }

  async function search() {
    clearSearch();
    const mine = latest.current;
    try {
      const person = await findPerson(name);
      if (mine === latest.current) setFound(person);
    } catch (reason) {
      if (mine === latest.current) setError(errorMessage(reason));
    }
  }

  // Changes something, then shows the lists as they are now.
  async function run(change: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    clearSearch();
    try {
      await change();
    } catch (reason) {
      setError(errorMessage(reason));
    }
    await refresh();
    setBusy(false);
  }

  const add = (person: Person) =>
    run(async () => {
      await addFriend(person.username);
      setName("");
    });
  const accept = (person: Person) => run(() => acceptFriend(person.username));
  const remove = (person: Person) => run(() => removeFriend(person.username));

  if (loggedOut) {
    return (
      <>
        <h2 className="text-xl">Friends</h2>
        <p className="mt-1 text-quiet">Log in to see your friends.</p>
      </>
    );
  }

  const { friends = [], received = [], sent = [] } = plan?.people ?? {};
  return (
    <div className="space-y-5">
      <h2 className="text-xl">Friends</h2>

      {received.length > 0 && (
        <Group title="Wants to be friends">
          {received.map((person) => (
            <PersonRow key={person.username} person={person}>
              <div className="grid basis-full grid-cols-2 gap-2">
                <button
                  type="button"
                  aria-label={`Accept ${person.username}`}
                  onClick={() => accept(person)}
                  className="h-11 bg-ink text-white"
                >
                  Accept
                </button>
                <button
                  type="button"
                  aria-label={`Decline ${person.username}`}
                  onClick={() => remove(person)}
                  className="h-11 border border-[#767676]"
                >
                  Decline
                </button>
              </div>
            </PersonRow>
          ))}
        </Group>
      )}

      <form
        onSubmit={(submit) => {
          submit.preventDefault();
          search();
        }}
      >
        <label htmlFor="add-friend">Add a friend</label>
        <div className="flex gap-2">
          <input
            id="add-friend"
            value={name}
            placeholder="Username"
            required
            pattern="[A-Za-z0-9_]{3,20}"
            title="3 to 20 letters, numbers or underscores"
            autoComplete="off"
            autoCapitalize="none"
            onChange={(change) => {
              setName(change.target.value);
              clearSearch();
            }}
            className="h-11 w-full min-w-0 border border-neutral-400 px-2"
          />
          <button className="h-11 shrink-0 border border-[#767676] px-4">Search</button>
        </div>
        {error && (
          <p role="alert" className="mt-2">
            {error}
          </p>
        )}
        {found && (
          <ul className="mt-3">
            <PersonRow person={found}>
              {found.status === "none" && (
                <button
                  type="button"
                  aria-label={`Add ${found.username}`}
                  onClick={() => add(found)}
                  className="h-11 bg-ink px-4 text-white"
                >
                  Add
                </button>
              )}
              {found.status !== "none" && <p className="text-quiet">{answers[found.status]}</p>}
            </PersonRow>
          </ul>
        )}
      </form>

      {sent.length > 0 && (
        <Group title="Waiting for an answer">
          {sent.map((person) => (
            <PersonRow key={person.username} person={person}>
              <RedButton label="Cancel" person={person} onClick={() => remove(person)} />
            </PersonRow>
          ))}
        </Group>
      )}

      {friends.length > 0 && (
        <Group title="Your friends">
          {friends.map((person) => (
            <PersonRow key={person.username} person={person}>
              <RedButton
                label="Remove"
                person={person}
                onClick={() => {
                  if (confirm(`Remove ${person.username} from your friends?`)) remove(person);
                }}
              />
            </PersonRow>
          ))}
        </Group>
      )}

      {plan && friends.length === 0 && (
        <p className="text-quiet">Add a friend to start inviting them to events.</p>
      )}
      {!plan && <p className="text-quiet">{loadError ?? "Loading..."}</p>}
    </div>
  );
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3>{title}</h3>
      <ul className="mt-2 space-y-3">{children}</ul>
    </section>
  );
}

function RedButton({
  label,
  person,
  onClick,
}: {
  label: string;
  person: Person;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={`${label} ${person.username}`}
      onClick={onClick}
      className="h-11 text-[#a3171b]"
    >
      {label}
    </button>
  );
}
