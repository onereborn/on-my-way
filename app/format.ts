// Times from Python are local, like "2027-01-08T08:30".
export function formatTime(localTime: string | Date) {
  return new Date(localTime).toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
  });
}

export function formatDate(localTime: string | Date) {
  return new Date(localTime).toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}
