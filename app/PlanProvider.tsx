"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { setAccount, useAccount, useStartPlace } from "./account";
import {
  errorMessage,
  getClashes,
  getLeaveBy,
  getMe,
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

  // Someone logged in or out, so clear everything the last person had on screen.
  const person = useAccount()?.id;
  const [shownTo, setShownTo] = useState(person);
  if (person !== shownTo) {
    setShownTo(person);
    setPlan(undefined);
    setError(undefined);
    setFrom(undefined);
    setMode(undefined);
  }

  const latest = useRef(0); // so a slow answer for the last person is ignored
  const refresh = useCallback(() => {
    const mine = ++latest.current;
    return loadPlan().then(
      (loaded) => {
        if (mine !== latest.current) return;
        setPlan(loaded);
        setError(undefined);
      },
      (reason) => {
        if (mine !== latest.current) return;
        setError(errorMessage(reason));
        // They might have logged out in another tab, so check who is logged in.
        getMe().then(setAccount, () => {});
      },
    );
  }, []);

  // Load now and when someone logs in or out, then every minute so "next event" stays right.
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 60_000);
    return () => clearInterval(timer);
  }, [refresh, person]);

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
