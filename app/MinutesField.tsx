"use client";

import { useState } from "react";

const STEP = 5;

// A number of minutes, typed in or changed with the minus and plus buttons.
export default function MinutesField({
  label,
  name,
  defaultMinutes,
}: {
  label: string;
  name: string;
  defaultMinutes: number;
}) {
  const [minutes, setMinutes] = useState(String(defaultMinutes));

  const add = (amount: number) =>
    setMinutes((current) => String(Math.max(0, Number(current) + amount)));

  return (
    <div className="flex items-center justify-between gap-4">
      <label htmlFor={name}>{label}</label>
      <div className="flex h-11 shrink-0 border border-neutral-400">
        <button
          type="button"
          aria-label={`${label}, ${STEP} minutes less`}
          onClick={() => add(-STEP)}
          className="w-11 text-2xl/none"
        >
          &minus;
        </button>
        <div className="flex items-center border-x border-neutral-400 px-2">
          <input
            id={name}
            name={name}
            type="number"
            min="0"
            required
            value={minutes}
            onChange={(change) => setMinutes(change.target.value)}
            className="h-full w-10 [appearance:textfield] text-right [&::-webkit-inner-spin-button]:appearance-none"
          />
          <span className="pl-1">min</span>
        </div>
        <button
          type="button"
          aria-label={`${label}, ${STEP} minutes more`}
          onClick={() => add(STEP)}
          className="w-11 text-2xl/none"
        >
          +
        </button>
      </div>
    </div>
  );
}
