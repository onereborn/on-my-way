"use client";

import { useState } from "react";
import AcceptDecline from "./AcceptDecline";
import { usePlan } from "./PlanProvider";
import { acceptInvite, declineInvite, errorMessage, type Invite } from "./requests";

// Accept and Decline for one invite, on the main page and in the bell.
export default function InviteAnswer({ invite: { event } }: { invite: Invite }) {
  const { refresh } = usePlan();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  // The invite goes from the page once it's answered, or if it was taken back.
  async function answer(send: (eventId: string) => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    try {
      await send(event.id);
    } catch (reason) {
      setError(errorMessage(reason));
    }
    await refresh();
    setBusy(false);
  }

  return (
    <div className="mt-3">
      <AcceptDecline
        name={event.title}
        onAccept={() => answer(acceptInvite)}
        onDecline={() => answer(declineInvite)}
      />
      {error && (
        <p role="alert" className="mt-2">
          {error}
        </p>
      )}
    </div>
  );
}
