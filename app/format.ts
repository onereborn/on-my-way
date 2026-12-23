export type Clock = "12" | "24";
export type Distance = "km" | "miles";

// Times from Python are local, like "2027-01-08T08:30".
export function formatTime(localTime: string | Date, clock: Clock = "12") {
  return new Date(localTime).toLocaleTimeString("en-US", {
    hour: clock === "24" ? "2-digit" : "numeric",
    minute: "2-digit",
    hourCycle: clock === "24" ? "h23" : "h12",
  });
}

export function formatDate(localTime: string | Date) {
  return new Date(localTime).toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
  });
}

// The day part of a local time, like "2027-01-08".
export function toDay(date: Date) {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

export function formatLength(minutes: number) {
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor((minutes % 1440) / 60);
  if (days) return `${days} ${days === 1 ? "day" : "days"} ${hours} h`;
  if (hours) return `${hours} h ${minutes % 60} min`;
  return `${minutes} min`;
}

export function formatDistance(km: number, distance: Distance) {
  return distance === "km" ? `${km} km` : `${Math.round(km * 6.21371) / 10} miles`;
}
