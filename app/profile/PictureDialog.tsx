"use client";

import { useRef, useState } from "react";
import Dialog from "../Dialog";
import ProfilePicture from "../ProfilePicture";
import { errorMessage, savePicture, type Picture, type User } from "../requests";

const emojis = [
  ..."🦊🐻🐼🐸🦁🐨",
  ..."🐵🐙🦄🐝🐧😎",
  ..."🤠👻🤖👽🚲🚀",
  ..."🌵🍕⚽🎧🎸🌈",
];

// The same colours as the themes in Settings.
const colours = {
  blue: "#1d3fd8",
  green: "#14703c",
  purple: "#6d28c9",
  red: "#b3202a",
  orange: "#b4480e",
  black: "#111111",
};

export default function PictureDialog({
  picture,
  onSaved,
  onClose,
}: {
  picture?: Picture | null;
  onSaved: (user: User) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [picked, setPicked] = useState(picture ?? { emoji: emojis[0], colour: colours.blue });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string>();

  async function save() {
    if (saving) return;
    setSaving(true);
    setError(undefined);
    try {
      onSaved(await savePicture(picked));
      dialog.current?.close();
    } catch (reason) {
      setError(errorMessage(reason));
      setSaving(false);
    }
  }

  return (
    <Dialog ref={dialog} title="Your picture" onClose={onClose}>
      <ProfilePicture picture={picked} className="mx-auto mt-2 size-20 text-4xl" />

      <h3 className="mt-4">Emoji</h3>
      <div role="group" aria-label="Emoji" className="mt-1 grid grid-cols-6 gap-1">
        {emojis.map((emoji) => (
          <button
            key={emoji}
            type="button"
            aria-pressed={emoji === picked.emoji}
            onClick={() => setPicked({ ...picked, emoji })}
            className={`h-11 text-2xl hover:bg-neutral-200 ${
              emoji === picked.emoji ? "outline-2 outline-ink" : ""
            }`}
          >
            {emoji}
          </button>
        ))}
      </div>

      <h3 className="mt-4">Colour</h3>
      <div role="group" aria-label="Colour" className="mt-2 flex flex-wrap gap-3">
        {Object.entries(colours).map(([name, colour]) => (
          <button
            key={name}
            type="button"
            aria-label={name}
            aria-pressed={colour === picked.colour}
            title={name}
            onClick={() => setPicked({ ...picked, colour })}
            style={{ backgroundColor: colour }}
            className={`size-11 outline-offset-2 ${
              colour === picked.colour ? "outline-2 outline-ink" : ""
            }`}
          />
        ))}
      </div>

      {error && (
        <p role="alert" className="mt-4">
          {error}
        </p>
      )}
      <div className="mt-6 grid grid-cols-2 gap-4">
        <button type="button" onClick={save} className="h-12 bg-ink text-white">
          {saving ? "Saving..." : "Save picture"}
        </button>
        <button
          type="button"
          onClick={() => dialog.current?.close()}
          className="h-12 border border-[#767676]"
        >
          Cancel
        </button>
      </div>
    </Dialog>
  );
}
