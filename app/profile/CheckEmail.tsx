"use client";

import { useState } from "react";
import { errorMessage, sendVerifyCode, verifyEmail, type User } from "../requests";
import AccountForm, { CodeField } from "./AccountForm";

// Asks for the code emailed after signing up, to prove the address is theirs.
export default function CheckEmail({
  email,
  onChecked,
}: {
  email: string;
  onChecked: (user: User) => void;
}) {
  const [message, setMessage] = useState<string>();

  async function sendAgain() {
    setMessage("Sending...");
    try {
      await sendVerifyCode();
      setMessage("We've sent a new code. The old one no longer works.");
    } catch (reason) {
      setMessage(errorMessage(reason));
    }
  }

  return (
    <section className="mt-8 border-t border-line pt-6">
      <h2 className="text-2xl">Check your email</h2>
      <p className="mt-1 text-quiet">
        Type in the code we emailed to {email}. Each code works for 15 minutes.
      </p>
      <AccountForm
        button="Check code"
        onSend={async (read) => onChecked(await verifyEmail(read("code")))}
      >
        <CodeField />
      </AccountForm>
      <button type="button" onClick={sendAgain} className="mt-4 underline">
        Send a new code
      </button>
      <p role="status" className="text-sm text-quiet">
        {message}
      </p>
    </section>
  );
}
