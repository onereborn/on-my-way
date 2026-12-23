"use client";

import { useRef, useState } from "react";
import Dialog from "./Dialog";
import FriendTicks from "./FriendTicks";
import { errorMessage, type SavedEvent } from "./requests";
import { useInviting } from "./useGuests";

// What the Invite button on an event opens.
export default function InviteDialog({
  event,
  onClose,
}: {
  event: SavedEvent;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { ticks, save } = useInviting(event);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();

  async function submit() {
    setSaving(true);
    setError(undefined);
    try {
      await save(event.id);
      dialog.current?.close();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog ref={dialog} title="Invite friends" onClose={onClose}>
      <form
        className="mt-4 grid grid-cols-2 gap-4"
        onSubmit={(submitted) => {
          submitted.preventDefault();
          submit();
        }}
      >
        <div className="col-span-2 wrap-anywhere">
          <FriendTicks
            label={`Who to invite to ${event.title}`}
            hint="They can see what it is, even if it's private."
            {...ticks}
          />
        </div>
        {error && (
          <p role="alert" className="col-span-2">
            {error}
          </p>
        )}
        <button disabled={saving} className="h-12 bg-ink text-paper">
          {saving ? "Saving..." : "Save invites"}
        </button>
        <button
          type="button"
          onClick={() => dialog.current?.close()}
          className="h-12 border border-edge"
        >
          Cancel
        </button>
      </form>
    </Dialog>
  );
}
