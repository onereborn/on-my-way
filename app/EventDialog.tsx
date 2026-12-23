"use client";

import { useRef } from "react";
import Dialog from "./Dialog";
import EventForm, { type Draft } from "./EventForm";
import type { SavedEvent } from "./requests";

// Pops up over the page to add an event, or to edit the one it is given.
export default function EventDialog({
  event,
  draft,
  onSaved,
  onClose,
}: {
  event?: SavedEvent;
  draft?: Draft; // what a new event starts with
  onSaved?: (event: SavedEvent) => void;
  onClose: () => void; // saved or not
}) {
  const dialog = useRef<HTMLDialogElement>(null);

  return (
    <Dialog ref={dialog} title={event ? "Edit event" : "Add event"} onClose={onClose}>
      <EventForm
        event={event}
        draft={draft}
        onSaved={onSaved}
        onClose={() => dialog.current?.close()}
      />
    </Dialog>
  );
}
