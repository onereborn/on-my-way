import Image from "next/image";
import Planner from "./Planner";

// Rough layout from the first sketch. Black, white and grey only:
// colours, fonts and content come from the final design.
const line = "border-neutral-400";

export default function Home() {
  return (
    <main className="flex min-h-dvh flex-col bg-white text-ink">
      <h1 className="sr-only">OnMyWay</h1>

      <header
        className={`flex h-[9dvh] min-h-16 shrink-0 items-center gap-6 border-b px-4 ${line}`}
      >
        <div className="mr-auto flex h-13 min-w-0 items-center gap-3">
          <Image
            src="/logo.svg"
            alt="OnMyWay logo"
            width={368}
            height={503}
            loading="eager"
            className="h-full w-auto"
          />
          <Image
            src="/wordmark.svg"
            alt="OMW"
            width={756}
            height={250}
            loading="eager"
            className="hidden h-1/2 w-auto min-w-0 object-contain md:block"
          />
        </div>
        <Icon label="Alerts">
          <path d="M4 17h16l-2-3V9a6 6 0 0 0-12 0v5z" />
          <path d="M10 20h4" />
        </Icon>
        <Icon label="Friends" boxed>
          <circle cx="8" cy="7" r="3" />
          <path d="M2 20c0-5 2-8 6-8s6 3 6 8" />
          <circle cx="17" cy="7" r="3" />
          <path d="M15 12.300c4-1 7 2 7 7.700" />
        </Icon>
        <Icon label="Profile">
          <circle cx="12" cy="7" r="3" />
          <path d="M6 20c0-5 2-8 6-8s6 3 6 8" />
        </Icon>
        <Icon label="Menu">
          <path d="M2 6h20M8 12h14M13 18h9" />
        </Icon>
      </header>

      <Planner />
    </main>
  );
}

function Icon({
  label,
  boxed = false,
  children,
}: {
  label: string;
  boxed?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center text-sm">
      <div className={`border p-1 ${boxed ? line : "border-transparent"}`}>
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          className="size-6 fill-none stroke-current"
          strokeWidth="1.5"
        >
          {children}
        </svg>
      </div>
      {label}
    </div>
  );
}
