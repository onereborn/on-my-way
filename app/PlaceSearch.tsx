"use client";

import { useRef, useState } from "react";
import { errorMessage, findPlaces, type Place } from "./requests";

// A place box with a Search button. Matches drop down underneath to pick from.
// It only searches when asked: the free search service bans searching as you type.
export default function PlaceSearch({
  id,
  name,
  text,
  placeholder,
  required = false,
  onType,
  onPick,
}: {
  id: string; // the parent's <label> points at this
  name?: string;
  text: string;
  placeholder?: string;
  required?: boolean;
  onType: (text: string) => void;
  onPick: (place: Place) => void; // comes with a short name, like "Big Ben"
}) {
  const [matches, setMatches] = useState<Place[]>([]);
  const [message, setMessage] = useState<string>();
  const latest = useRef(0); // so a slow answer to an old search is ignored

  function clear() {
    latest.current += 1;
    setMatches([]);
    setMessage(undefined);
  }

  async function search() {
    clear();
    const wanted = text.trim();
    if (wanted.length < 3) {
      setMessage("Type at least 3 letters to search.");
      return;
    }

    const mine = latest.current;
    setMessage("Searching...");
    try {
      const found = await findPlaces(wanted);
      if (mine !== latest.current) return;
      setMatches(found);
      setMessage(
        found.length ? undefined : "No places found. Check the spelling or add the town.",
      );
    } catch (reason) {
      if (mine === latest.current) setMessage(errorMessage(reason));
    }
  }

  return (
    <div
      onBlur={(blur) => {
        if (!blur.currentTarget.contains(blur.relatedTarget)) setMatches([]);
      }}
      onKeyDown={(key) => {
        if (key.key === "Escape" && matches.length) {
          key.preventDefault(); // close the matches, not the whole form
          setMatches([]);
        }
      }}
    >
      <div className="relative flex gap-2">
        <input
          id={id}
          name={name}
          value={text}
          placeholder={placeholder}
          required={required}
          pattern={required ? ".*\\S.*" : undefined} // not just spaces
          maxLength={200}
          autoComplete="off"
          onChange={(change) => {
            clear();
            onType(change.target.value);
          }}
          onKeyDown={(key) => {
            if (key.key !== "Enter") return;
            key.preventDefault(); // search, rather than save the form
            search();
          }}
          className="h-11 w-full min-w-0 border border-neutral-400 px-2"
        />
        <button
          type="button"
          onClick={search}
          className="h-11 shrink-0 border border-[#767676] px-4"
        >
          Search
        </button>
        {matches.length > 0 && (
          <ul
            aria-label="Matching places"
            // Keeps the box focused, so the list isn't closed before the click lands.
            onMouseDown={(press) => press.preventDefault()}
            className="absolute inset-x-0 top-full z-10 mt-1 border border-neutral-400 bg-white shadow-lg"
          >
            {matches.map((match) => {
              const short = shortName(match.name);
              return (
                <li key={`${match.lat} ${match.lng} ${match.name}`}>
                  <button
                    type="button"
                    onClick={() => {
                      clear();
                      onPick({ ...match, name: short });
                    }}
                    className="block w-full px-2 py-1.5 text-left hover:bg-neutral-200 focus-visible:bg-neutral-200"
                  >
                    {short}
                    <span className="block text-sm text-quiet">{match.name}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
      <p role="status" className="text-sm text-quiet">
        {message}
      </p>
    </div>
  );
}

// "Big Ben, Bridge Street, London..." becomes "Big Ben",
// and "10, Downing Street, London..." becomes "10 Downing Street".
function shortName(name: string) {
  const [first, second] = name.split(", ");
  const isHouseNumber = /^\d+[a-z]?([-/]\d+)?$/i.test(first);
  return isHouseNumber && second ? `${first} ${second}` : first;
}
