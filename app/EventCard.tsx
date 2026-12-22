import type { CalendarEvent } from "./types";

type EventCardProps = {
  event: CalendarEvent;
  leaveBy: string; // local time from Python, like "2027-01-08T08:30"
};

function formatTime(localTime: string) {
  return new Date(localTime).toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
  });
}

export default function EventCard({ event, leaveBy }: EventCardProps) {
  return (
    <article className="max-w-md rounded-2xl border border-foreground/15 p-6">
      <h2 className="text-xl font-semibold">{event.title}</h2>
      <p className="text-foreground/70">{event.place}</p>
      <p className="mt-4 text-4xl font-bold">
        Leave by{" "}
        <time dateTime={leaveBy} className="whitespace-nowrap">
          {formatTime(leaveBy)}
        </time>
      </p>
    </article>
  );
}
