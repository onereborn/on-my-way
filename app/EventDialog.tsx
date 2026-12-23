"use client";

import { useEffect, useRef } from "react";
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

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-labelledby="event-dialog-title"
      onClose={onClose}
      className="m-auto w-[calc(100%-2rem)] max-w-lg bg-white p-4 text-ink sm:p-6 backdrop:bg-black/50"
    >
      <h2 id="event-dialog-title" className="text-2xl">
        {event ? "Edit event" : "Add event"}
      </h2>
      <EventForm
        event={event}
        day={day}
        onCancel={() => dialog.current?.close()}
        onSaved={() => {
          dialog.current?.close();
          onSaved();
        }}
      />
    </dialog>
  );
}
