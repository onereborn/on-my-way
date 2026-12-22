"use client";

import { useState } from "react";
import { addEvent, errorMessage } from "./requests";

const field = "block w-full border border-neutral-400 px-2 py-1";

export default function EventForm({ onAdded }: { onAdded: () => void }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();

  async function save(form: HTMLFormElement) {
    const data = new FormData(form);
    const text = (name: string) => String(data.get(name)).trim();

    setSaving(true);
    setError(undefined);
    try {
      await addEvent({
        title: text("title"),
        place: text("place"),
        start: text("start"),
        end: text("end") || undefined,
        travelMinutes: Number(text("travelMinutes")),
        readyMinutes: Number(text("readyMinutes")),
      });
      form.reset();
      onAdded();
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      className="mt-2 grid grid-cols-2 gap-2"
      onSubmit={(submit) => {
        submit.preventDefault();
        save(submit.currentTarget);
      }}
    >
      <label>
        Title
        <input name="title" required className={field} />
      </label>
      <label>
        Place
        <input name="place" required className={field} />
      </label>
      <label>
        Starts
        <input name="start" type="datetime-local" required className={field} />
      </label>
      <label>
        Ends (for clash warnings)
        <input name="end" type="datetime-local" className={field} />
      </label>
      <label>
        Travel minutes
        <input name="travelMinutes" type="number" min="0" required className={field} />
      </label>
      <label>
        Minutes to get ready
        <input name="readyMinutes" type="number" min="0" required className={field} />
      </label>
      <button disabled={saving} className="border border-neutral-400 px-2 py-1">
        {saving ? "Saving..." : "Save event"}
      </button>
      {error && (
        <p role="alert" className="col-span-2">
          {error}
        </p>
      )}
    </form>
  );
}
