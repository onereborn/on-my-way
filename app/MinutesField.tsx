const STEP = 5;

// A number of minutes, typed in or changed with the minus and plus buttons.
export default function MinutesField({
  id,
  minutes,
  onChange,
}: {
  id: string; // for its label
  minutes: number;
  onChange: (minutes: number) => void;
}) {
  return (
    <div className="flex h-11 border border-field">
      <button
        type="button"
        aria-label={`${STEP} minutes less`}
        onClick={() => onChange(Math.max(0, minutes - STEP))}
        className="w-11 shrink-0 text-2xl/none"
      >
        &minus;
      </button>
      <div className="flex min-w-0 flex-1 items-center border-x border-field">
        <input
          id={id}
          inputMode="numeric"
          autoComplete="off"
          value={minutes}
          // Only digits, and not so many that the end is thousands of years away.
          onChange={({ target }) => onChange(Number(target.value.replace(/\D/g, "").slice(0, 5)))}
          className="h-full w-1/2 text-right"
        />
        <span className="pl-1">min</span>
      </div>
      <button
        type="button"
        aria-label={`${STEP} minutes more`}
        onClick={() => onChange(minutes + STEP)}
        className="w-11 shrink-0 text-2xl/none"
      >
        +
      </button>
    </div>
  );
}
