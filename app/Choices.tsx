// A row of joined buttons to pick one thing from, like Walk, Bike and Drive.
export default function Choices<T extends string | number>({
  label,
  options,
  value,
  onChange,
  className = "",
}: {
  label: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={`flex ${className}`}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={`-ml-px h-11 border border-edge px-4 first:ml-0 ${
            option.value === value ? "bg-ink text-paper" : ""
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
