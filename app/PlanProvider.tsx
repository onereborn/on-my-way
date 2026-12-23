"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { setAccount, useAccount, useStartPlace } from "./account";
import { eventBefore, isSoon } from "./dayOrder";
import {
  errorMessage,
  getClashes,
  getLeaveBy,
  getMe,
  isLoggedOut,
  listEvents,
  listInvites,
  listPeople,
  type Clash,
  type Invite,
  type People,
  type Place,
  type SavedEvent,
  type TravelMode,
} from "./requests";
import { useSettings } from "./settings";
import { isAt, useHere } from "./useHere";
import { useNow } from "./useNow";
import { usePlaceOf, useTrip } from "./useTrip";

type Plan = {
  events: SavedEvent[];
  clashes: Clash[];
  people: People; // friends and friend requests
  next?: SavedEvent;
  leaveBy?: string;
};

async function loadPlan(): Promise<Omit<Plan, "clashes">> {
  const [events, people] = await Promise.all([
    listEvents(), // already in time order
    listPeople(),
  ]);
  const now = new Date();
  const next = events.find((event) => new Date(event.start) > now);
  const leaveBy = next && (await getLeaveBy(next));
  return { events, people, next, leaveBy };
}

function useLoadedPlan() {
  const settings = useSettings();
  const startPlace = useStartPlace();
  const [plan, setPlan] = useState<Plan>();
  const [invites, setInvites] = useState<Invite[]>([]); // the ones waiting for an answer
  const [error, setError] = useState<string>();
  // Until these are chosen on the map, they're worked out below.
  // Null means the starting place was cleared, and "here" follows where they are.
  const [chosenFrom, setFrom] = useState<Place | "here" | null>();
  const [chosenMode, setMode] = useState<TravelMode>();
  const mode = chosenMode ?? settings.travel;
  const account = useAccount();
  const now = useNow();
  const { here, locate } = useHere(Boolean(account));

  // Where trips on other days start.
  const usualFrom =
    chosenFrom === undefined || chosenFrom === "here"
      ? (startPlace ?? here)
      : (chosenFrom ?? undefined);

  // The next trip starts from where they are now. If that isn't known, it starts from
  // the event they're coming from, or else from home.
  const next = plan?.next;
  const lastPlace = usePlaceOf(next && eventBefore(plan.events, next));
  let from = usualFrom;
  let fromLastEvent = false;
  if (chosenFrom === "here") {
    from = here;
  } else if (chosenFrom === undefined && next && now) {
    // Some computers only know their location to within a few kilometres.
    if (here && here.accuracy <= 1000 && isSoon(next, now)) {
      from = startPlace && isAt(here, startPlace) ? startPlace : here;
    } else if (lastPlace) {
      from = lastPlace;
      fromLastEvent = true;
    }
  }
  const way = useTrip(next, from, mode);

  // The event straight after that one, and the way between them.
  const following = next && plan.events[plan.events.findIndex(({ id }) => id === next.id) + 1];
  const goesOn = following && eventBefore(plan.events, following)?.id === next.id;
  const onward = useTrip(goesOn ? following : undefined, usePlaceOf(next), mode);

  // Someone logged in or out, so clear everything the last person had on screen.
  const person = account && account.id; // null when logged out, undefined until we know
  const [shownTo, setShownTo] = useState(person);
  if (person !== shownTo) {
    setShownTo(person);
    setPlan(undefined);
    setInvites([]);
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
    return loadPlan().then((loaded) => {
      if (mine !== latest.current) return;
      const ids = new Set(loaded.events.map((event) => event.id));
      // Show the events now. Checking for clashes can take a lot longer, as it finds
      // the way between them, so keep the last ones until then.
      setPlan((last) => ({
        ...loaded,
        clashes: (last?.clashes ?? []).filter(
          (clash) => ids.has(clash.firstId) && ids.has(clash.secondId),
        ),
      }));
      setError(undefined);
      getClashes(loaded.events, mode).then((clashes) => {
        if (mine === latest.current) setPlan({ ...loaded, clashes });
      }, failed);
      // Separate from the events, so a problem with invites can't hide the calendar.
      return listInvites().then((all) => {
        if (mine !== latest.current) return;
        const now = new Date();
        setInvites(
          all.filter(
            ({ answer, event }) =>
              answer === "waiting" && new Date(event.end ?? event.start) > now,
          ),
        );
      }, failed);
    }, failed);
  }, [person, mode]);

  // Load now, and when someone logs in or out or picks walk, bike or drive. Then every minute so "next event" stays right.
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 60_000);
    return () => clearInterval(timer);
  }, [refresh]);

  return {
    plan,
    invites,
    error,
    setError,
    refresh,
    from,
    fromLastEvent,
    usualFrom,
    setFrom,
    locate,
    mode,
    setMode,
    way,
    following: goesOn ? following : undefined,
    onward: onward.trip,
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
