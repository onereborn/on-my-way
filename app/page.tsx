import Image from "next/image";
import Planner from "./Planner";

// Rough layout from the first sketch. Black, white and grey only:
// colours, fonts and content come from the final design.
const line = "border-neutral-400";

export default function Home() {
  return (
    <main className="flex h-dvh bg-white text-black">
      <h1 className="sr-only">OnMyWay</h1>

      <div className={`flex w-1/2 flex-col border-r ${line}`}>
        <header
          className={`flex h-[9%] shrink-0 items-center gap-4 border-b px-4 ${line}`}
        >
          <div className="mr-auto flex h-4/5 min-w-0 items-center gap-3">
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
          <div className={`border p-1 ${line}`}>
            <Icon label="Two people">
              <circle cx="8" cy="7" r="3" />
              <path d="M2 20c0-5 2-8 6-8s6 3 6 8" />
              <circle cx="17" cy="7" r="3" />
              <path d="M15 12.300c4-1 7 2 7 7.700" />
            </Icon>
          </div>
          <Icon label="One person">
            <circle cx="12" cy="7" r="3" />
            <path d="M6 20c0-5 2-8 6-8s6 3 6 8" />
          </Icon>
          <Icon label="Bell">
            <path d="M4 17h16l-2-3V9a6 6 0 0 0-12 0v5z" />
            <path d="M10 20h4" />
          </Icon>
          <Icon label="Menu">
            <path d="M2 6h20M8 12h14M13 18h9" />
          </Icon>
        </header>

        <Planner />
      </div>

      <section className="flex w-1/2 items-center justify-center">
        <h2 className="text-2xl/6">Map</h2>
      </section>
    </main>
  );
}

function Icon({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <svg
      role="img"
      aria-label={label}
      viewBox="0 0 24 24"
      className="size-6 fill-none stroke-current"
      strokeWidth="1.5"
    >
      {children}
    </svg>
  );
}
