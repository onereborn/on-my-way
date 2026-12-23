import { formatLength } from "./format";
import { usePlan } from "./PlanProvider";
import { createSaved } from "./saved";
import { useFormatTime, useSettings } from "./settings";
import { useNow } from "./useNow";

export type Alert = { key: string; title: string; detail: string };

const seenAlerts = createSaved<{ keys: string[] }>("omw-seen-alerts", { keys: [] });

// What the bell shows: nearly time to leave, clashes found by Python, and friend requests.
export function useAlerts() {
  const { plan, leaveBy, travelMinutes } = usePlan();
  const { alertMinutes } = useSettings();
  const { keys: seen } = seenAlerts.useSaved();
  const formatTime = useFormatTime();
  const now = useNow();
  const alerts: Alert[] = [];

  const next = plan?.next;
  if (next && leaveBy && now) {
    const minutes = Math.round((new Date(leaveBy).getTime() - now.getTime()) / 60_000);
    if (minutes <= alertMinutes) {
      const due = minutes <= 0;
      const when = due ? "now" : `in ${formatLength(minutes)}`;
      const start = formatTime(next.start);
      const travelling = travelMinutes > 0; // or else it can only say when the event starts
      alerts.push({
        // Counts as new again once it is time to go.
        key: `leave ${next.id} ${next.start} ${due ? "now" : "soon"}`,
        title: travelling ? `Leave ${when} for ${next.title}` : `${next.title} starts ${when}`,
        detail: travelling
          ? `Leave by ${formatTime(leaveBy)} to be at ${next.place} for ${start}.`
          : `It starts at ${start} at ${next.place}.`,
      });
    }
  }
  for (const clash of plan?.clashes ?? []) {
    alerts.push({
      key: `clash ${clash.firstId} ${clash.secondId} ${clash.message}`,
      title: "Clash",
      detail: clash.message,
    });
  }
  for (const { username } of plan?.people.received ?? []) {
    alerts.push({
      key: `friend ${username}`,
      title: "Friend request",
      detail: `${username} wants to be friends.`,
    });
  }

  return {
    alerts,
    unseen: alerts.filter((alert) => !seen.includes(alert.key)).length,
    markSeen: () => seenAlerts.save({ keys: alerts.map((alert) => alert.key) }),
  };
}
