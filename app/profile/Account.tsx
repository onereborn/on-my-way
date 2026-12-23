"use client";

import { useEffect, useState } from "react";
import { setAccount, useAccount } from "../account";
import { errorMessage, getMe, logOut } from "../requests";
import CheckEmail from "./CheckEmail";
import LoggedOut from "./LoggedOut";

// Your profile when you're logged in, or the forms to log in and sign up.
export default function Account() {
  const user = useAccount(); // null when logged out
  const [error, setError] = useState<string>();

  useEffect(() => {
    getMe().then(setAccount, (reason) => setError(errorMessage(reason)));
  }, []);

  async function leave() {
    setError(undefined);
    try {
      await logOut();
      setAccount(null);
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  return (
    <>
      {user === undefined && !error && <p>Loading...</p>}
      {user === null && <LoggedOut onLoggedIn={setAccount} />}
      {user && (
        <>
          <h1 className="text-4xl">Profile</h1>
          <dl className="mt-6">
            <dt className="text-quiet">Username</dt>
            <dd className="text-xl break-words">{user.username}</dd>
            <dt className="mt-4 text-quiet">Email</dt>
            <dd className="text-xl break-words">{user.email}</dd>
          </dl>
          {user.verified === false && <CheckEmail email={user.email} onChecked={setAccount} />}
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
