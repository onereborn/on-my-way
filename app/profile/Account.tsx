"use client";

import { useEffect, useState } from "react";
import { errorMessage, getMe, logOut, type User } from "../requests";
import CheckEmail from "./CheckEmail";
import LoggedOut from "./LoggedOut";

// Your profile when you're logged in, or the forms to log in and sign up.
export default function Account() {
  const [user, setUser] = useState<User | null>(); // null when logged out
  const [error, setError] = useState<string>();

  useEffect(() => {
    getMe().then(setUser, (reason) => setError(errorMessage(reason)));
  }, []);

  async function leave() {
    setError(undefined);
    try {
      await logOut();
      setUser(null);
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  return (
    <>
      {user === undefined && !error && <p>Loading...</p>}
      {user === null && <LoggedOut onLoggedIn={setUser} />}
      {user && (
        <>
          <h1 className="text-4xl">Profile</h1>
          <dl className="mt-6">
            <dt className="text-quiet">Username</dt>
            <dd className="text-xl break-words">{user.username}</dd>
            <dt className="mt-4 text-quiet">Email</dt>
            <dd className="text-xl break-words">{user.email}</dd>
          </dl>
          {user.verified === false && <CheckEmail email={user.email} onChecked={setUser} />}
          <button
            type="button"
            onClick={leave}
            className="mt-8 h-12 w-full border border-[#767676]"
          >
            Log out
          </button>
        </>
      )}
      {error && (
        <p role="alert" className="mt-4">
          {error}
        </p>
      )}
    </>
  );
}
