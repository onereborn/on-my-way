"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useStartPlace } from "./account";
import {
  errorMessage,
  getClashes,
  getLeaveBy,
  listEvents,
  type Clash,
  type Place,
  type SavedEvent,
  type TravelMode,
} from "./requests";
import { useSettings } from "./settings";
import { useTrip } from "./useTrip";

type Plan = {
  events: SavedEvent[];
  clashes: Clash[];
  next?: SavedEvent;
  leaveBy?: string;
};

async function loadPlan(): Promise<Plan> {
  const events = await listEvents(); // already in time order
  const now = new Date();
  const next = events.find((event) => new Date(event.start) > now);
  const [clashes, leaveBy] = await Promise.all([
    getClashes(events),
    next && getLeaveBy(next),
  ]);
  return { events, clashes, next, leaveBy };
}

function useLoadedPlan() {
  const settings = useSettings();
  const startPlace = useStartPlace();
  const [plan, setPlan] = useState<Plan>();
  const [error, setError] = useState<string>();
  // Until these are chosen on the map, trips use the usual ones from Settings.
  // Null means the starting place was cleared.
  const [chosenFrom, setFrom] = useState<Place | null>();
  const [chosenMode, setMode] = useState<TravelMode>();
  const from = chosenFrom === undefined ? startPlace : (chosenFrom ?? undefined);
  const mode = chosenMode ?? settings.travel;
  const way = useTrip(plan?.next, from, mode);

  const refresh = useCallback(
    () =>
      loadPlan().then(
        (loaded) => {
          setPlan(loaded);
          setError(undefined);
        },
        (reason) => setError(errorMessage(reason)),
      ),
    [],
  );

  // Load now, then every minute so "next event" stays right.
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 60_000);
    return () => clearInterval(timer);
  }, [refresh]);

  return {
    plan,
    error,
    setError,
    refresh,
    from,
    setFrom,
    mode,
    setMode,
    way,
    // The map's time when there is a way there, or else the typed-in time.
    leaveBy: way.trip?.leaveBy ?? plan?.leaveBy,
    travelMinutes: way.trip?.minutes ?? plan?.next?.travelMinutes ?? 0,
  };
}

const PlanContext = createContext<ReturnType<typeof useLoadedPlan> | null>(null);

// Loads everything once and shares it between the top bar and the page.
export default function PlanProvider({ children }: { children: React.ReactNode }) {
  return <PlanContext value={useLoadedPlan()}>{children}</PlanContext>;
}

export function usePlan() {
  const plan = useContext(PlanContext);
  if (!plan) throw new Error("usePlan only works inside PlanProvider");
  return plan;
}
