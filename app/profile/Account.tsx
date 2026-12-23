"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { setAccount, useAccount } from "../account";
import { usePlan } from "../PlanProvider";
import ProfilePicture from "../ProfilePicture";
import { errorMessage, logOut, type User } from "../requests";
import CheckEmail from "./CheckEmail";
import LoggedOut from "./LoggedOut";
import PictureDialog from "./PictureDialog";

// Your profile when you're logged in, or the forms to log in and sign up.
export default function Account() {
  const user = useAccount(); // null when logged out
  const { error: loadError, refresh } = usePlan();
  const router = useRouter();
  const [opening, startOpening] = useTransition(); // on the way to the calendar
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState<string>();

  function loggedIn(next: User) {
    setAccount(next);
    // Anyone who still has to confirm their email stays here to do it.
    if (next.verified !== false) startOpening(() => router.replace("/"));
  }

  async function leave() {
    setError(undefined);
    try {
      await logOut();
      setAccount(null);
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  if (user === undefined && loadError) {
    return (
      <p role="alert">
        {loadError}{" "}
        <button type="button" onClick={refresh} className="underline">
          Try again
        </button>
      </p>
    );
  }
  if (user === undefined || opening) return <p>Loading...</p>;
  if (user === null) return <LoggedOut onLoggedIn={loggedIn} />;

  return (
    <>
      <h1 className="text-4xl">Profile</h1>
      <div className="mt-6 flex items-center gap-4">
        {user.picture && <ProfilePicture picture={user.picture} className="size-20 text-4xl" />}
        <button
          type="button"
          onClick={() => setPicking(true)}
          className="h-11 border border-[#767676] px-4"
        >
          {user.picture ? "Change picture" : "Choose a picture"}
        </button>
      </div>
      <dl className="mt-6">
        <dt className="text-quiet">Username</dt>
        <dd className="text-xl break-words">{user.username}</dd>
        <dt className="mt-4 text-quiet">Email</dt>
        <dd className="text-xl break-words">{user.email}</dd>
      </dl>
      {user.verified === false && <CheckEmail email={user.email} onChecked={setAccount} />}
      <button type="button" onClick={leave} className="mt-8 h-12 w-full border border-[#767676]">
        Log out
      </button>
      {error && (
        <p role="alert" className="mt-4">
          {error}
        </p>
      )}
      <Link href="/" className="mt-8 inline-block underline">
        Back to your calendar
      </Link>
      {picking && (
        <PictureDialog
          picture={user.picture}
          onSaved={setAccount}
          onClose={() => setPicking(false)}
        />
      )}
    </>
  );
}
