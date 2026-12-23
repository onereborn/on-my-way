export type CalendarEvent = {
  id: string;
  title: string;
  place: string;
  start: string; // like "2027-01-08T09:00"
  travelMinutes: number;
  readyMinutes: number;
  end?: string;
  lat?: number;
  lng?: number;
};