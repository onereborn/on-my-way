"use client";

import { useRef } from "react";
import Dialog from "./Dialog";
import EventForm from "./EventForm";
import type { SavedEvent } from "./requests";

// Pops up over the page to add an event, or to edit the one it is given.
export default function EventDialog({
  event,
  day,
  onClose,
  onSaved,
}: {
  event?: SavedEvent;
  day?: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);

  return (
    <Dialog ref={dialog} title={event ? "Edit event" : "Add event"} onClose={onClose}>
      <EventForm
        event={event}
        day={day}
        onCancel={() => dialog.current?.close()}
        onSaved={() => {
          dialog.current?.close();
          onSaved();
        }}
      />
    </Dialog>
  );
}
