"use client";

import { useEffect, useState } from "react";
import { formatLength } from "./format";
import { usePlan } from "./PlanProvider";
import { errorMessage, getRoute, type Place } from "./requests";
import { ways } from "./settings";

// How long it takes to get to a place, so nobody has to type it in. It starts from
// their usual place, and goes the same way as the map: walk, bike or drive.
export default function TravelTime({ to, arriveBy }: { to?: Place; arriveBy?: string }) {
  const { usualFrom: from, mode } = usePlan();
  const [answer, setAnswer] = useState<{ asked: string; minutes?: number; error?: string }>();
  const when = mode === "drive" ? arriveBy : undefined; // only traffic depends on the time
  const asked = [from?.lat, from?.lng, to?.lat, to?.lng, mode, when].join(" ");

  useEffect(() => {
    if (!from || !to) return;
    let current = true;
    getRoute(from, to, mode, when).then(
      ({ minutes }) => current && setAnswer({ asked, minutes }),
      (reason) => current && setAnswer({ asked, error: errorMessage(reason) }),
    );
    return () => {
      current = false;
    };
  }, [from, to, mode, when, asked]);

  const { minutes, error } = answer?.asked === asked ? answer : {};
  const found = from && to && minutes !== undefined;

  return (
    <p role="status" className={`wrap-anywhere ${found ? "text-mark" : "text-sm text-quiet"}`}>
      {!to && "Search and pick a match to get your travel time."}
      {to && !from && "Add a starting place on the map to get your travel time."}
      {to && from && !found && (error ?? "Working out your travel time...")}
      {found && `${formatLength(minutes)} ${ways[mode]} from ${from.name}`}
      {found && mode === "drive" && ", with usual traffic and parking"}
    </p>
  );
}
