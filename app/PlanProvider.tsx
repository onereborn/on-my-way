"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { setAccount, useAccount, useStartPlace } from "./account";
import {
  errorMessage,
  getClashes,
  getLeaveBy,
  getMe,
  isLoggedOut,
  listEvents,
  listPeople,
  type Clash,
  type People,
  type Place,
  type SavedEvent,
  type TravelMode,
} from "./requests";
import { useSettings } from "./settings";
import { useTrip } from "./useTrip";

type Plan = {
  events: SavedEvent[];
  clashes: Clash[];
  people: People; // friends and friend requests
  next?: SavedEvent;
  leaveBy?: string;
};

async function loadPlan(mode: TravelMode): Promise<Plan> {
  const [events, people] = await Promise.all([
    listEvents(), // already in time order
    listPeople(),
  ]);
  const now = new Date();
  const next = events.find((event) => new Date(event.start) > now);
  const [clashes, leaveBy] = await Promise.all([
    getClashes(events, mode),
    next && getLeaveBy(next),
  ]);
  return { events, clashes, people, next, leaveBy };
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
  const account = useAccount();
  const person = account && account.id; // null when logged out, undefined until we know
  const [shownTo, setShownTo] = useState(person);
  const [visit, setVisit] = useState(0); // goes up when someone leaves (see LoggedInOnly.tsx)
  if (person !== shownTo) {
    setShownTo(person);
    if (shownTo) setVisit(visit + 1);
    setPlan(undefined);
    setError(undefined);
    setFrom(undefined);
    setMode(undefined);
  }

  const latest = useRef(0); // so a slow answer for the last person is ignored
  const refresh = useCallback(() => {
    const mine = ++latest.current;
    const failed = (reason: unknown) => {
      if (mine !== latest.current) return;
      // Their log in ran out, or they logged out in another tab.
      if (isLoggedOut(reason)) setAccount(null);
      else setError(errorMessage(reason));
    };
    if (person === null) return Promise.resolve(); // nothing to load when logged out
    // Find out who they are first. That changes the account, which loads the plan.
    if (person === undefined) {
      return getMe().then((user) => {
        if (mine === latest.current) setAccount(user);
      }, failed);
    }
    return loadPlan(mode).then((loaded) => {
      if (mine !== latest.current) return;
      setPlan(loaded);
      setError(undefined);
    }, failed);
  }, [person, mode]);

  // Load now, and when someone logs in or out or picks walk, bike or drive. Then every minute so "next event" stays right.
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 60_000);
    return () => clearInterval(timer);
  }, [refresh]);

  return {
    visit,
    plan,
    error,
    setError,
    refresh,
    from,
    setFrom,
    mode,
    setMode,
    way,
    // The map's time when there is a way there, or else from minutes typed in before
    // the map did this. With neither, there are 0 minutes and it's just the start time.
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
