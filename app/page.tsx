import EventCard from "./EventCard";
import type { CalendarEvent } from "./types";

// Made-up data until the page is connected to /api/leave-by.
const sampleEvent: CalendarEvent = {
  id: "1",
  title: "Biology study group",
  place: "Central Library, Room 204",
  start: "2027-01-08T09:00",
  travelMinutes: 20,
  readyMinutes: 10,
};
const sampleLeaveBy = "2027-01-08T08:30";

export default function Home() {
  return (
    <main className="p-8">
      <h1 className="mb-6 text-3xl font-bold">OnMyWay</h1>
      <EventCard event={sampleEvent} leaveBy={sampleLeaveBy} />
    </main>
  );
}
