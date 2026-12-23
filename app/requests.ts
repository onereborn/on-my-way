import type { AccountSettings } from "./settings";
import type { CalendarEvent } from "./types";

// What the Python backend accepts and returns (see backend/main.py).
export type SavedEvent = CalendarEvent & {
  end?: string;
  lat?: number;
  lng?: number;
  sharedWith?: SharedWith;
  // Only on events you were invited to: who by, and the id of their event.
  host?: string;
  hostEventId?: string;
};
export type NewEvent = Omit<SavedEvent, "id" | "host" | "hostEventId">;
// Which friends can see what an event is. The others only see that you're busy.
export type SharedWith = "nobody" | "friends" | "selected";
export type Place = { name: string; lat: number; lng: number };
export type TravelMode = "walk" | "bike" | "drive";
export type Trip = {
  leaveBy: string;
  minutes: number;
  km: number;
  line: [number, number][]; // the way there, as [lat, lng] points
};
export type Clash = { firstId: string; secondId: string; message: string };

export type Picture = { emoji: string; colour: string }; // the colour is like "#1d3fd8"

export type User = {
  id: string;
  username: string;
  email: string;
  verified?: boolean; // whether they typed in the code we emailed them
  home?: Place | null; // where their trips usually start
  picture?: Picture | null; // null until they choose one
  settings?: Partial<AccountSettings> | null; // null until they change one
};

// Someone else, as much as you can see of them.
export type Person = {
  username: string;
  picture: Picture | null;
  // "sent" means you've asked them, and "received" means they've asked you.
  status: "none" | "sent" | "received" | "friends" | "you";
};
export type People = Record<"friends" | "received" | "sent", Person[]>;

export type Answer = "waiting" | "accepted" | "declined";
export type Guest = Person & { answer: Answer };
export type Invite = {
  answer: Answer;
  host: Person;
  event: Pick<SavedEvent, "id" | "title" | "place" | "start" | "end">;
};

// An event in a friend's calendar. If they haven't shared it with you, the title is
// "Busy" and there is no place.
export type FriendsEvent = {
  id: string;
  title: string;
  place?: string;
  start: string;
  end?: string;
  shared: boolean;
};

export type FreeTime = { start: string; end: string };

export async function listEvents(): Promise<SavedEvent[]> {
  return (await call("GET", "/api/events")).json();
}

export async function addEvent(event: NewEvent): Promise<SavedEvent> {
  return (await call("POST", "/api/events", event)).json();
}

export async function updateEvent(id: string, event: NewEvent): Promise<SavedEvent> {
  return (await call("PUT", `/api/events/${encodeURIComponent(id)}`, event)).json();
}

export async function deleteEvent(id: string) {
  await call("DELETE", `/api/events/${encodeURIComponent(id)}`);
}

export async function getLeaveBy(event: SavedEvent): Promise<string> {
  const { leaveBy } = await (await call("POST", "/api/leave-by", event)).json();
  return leaveBy;
}

export async function findPlaces(text: string): Promise<Place[]> {
  return (await call("GET", `/api/places?q=${encodeURIComponent(text)}`)).json();
}

// Works for events with a spot on the map. The leave-by uses the real travel time.
export async function getTrip(id: string, from: Place, mode: TravelMode): Promise<Trip> {
  const query = new URLSearchParams({
    fromLat: String(from.lat),
    fromLng: String(from.lng),
    mode,
  });
  return (await call("GET", `/api/events/${encodeURIComponent(id)}/trip?${query}`)).json();
}

// The way between two places, for an event that isn't saved yet.
export async function getRoute(
  from: Place,
  to: Place,
  mode: TravelMode,
  arriveBy?: string, // like "2027-01-08T09:00", for how busy the roads will be
): Promise<Omit<Trip, "leaveBy">> {
  const query = new URLSearchParams({
    fromLat: String(from.lat),
    fromLng: String(from.lng),
    toLat: String(to.lat),
    toLng: String(to.lng),
    mode,
  });
  if (arriveBy) query.set("arriveBy", arriveBy);
  return (await call("GET", `/api/route?${query}`)).json();
}

// Python can only compare events that have an end time. Ones that are over don't matter.
export async function getClashes(events: SavedEvent[], mode: TravelMode): Promise<Clash[]> {
  const now = new Date();
  const timed = events.filter((event) => event.end && new Date(event.end) > now);
  const { clashes } = await (await call("POST", `/api/clashes?mode=${mode}`, timed)).json();
  return clashes;
}

export async function listPeople(): Promise<People> {
  return (await call("GET", "/api/friends")).json();
}

export async function findPerson(username: string): Promise<Person> {
  return (await call("GET", `/api/people/${encodeURIComponent(username)}`)).json();
}

// Only asks them, unless they had already asked you.
export async function addFriend(username: string) {
  await call("POST", "/api/friends", { username });
}

export async function acceptFriend(username: string) {
  await call("POST", `/api/friends/${username}/accept`);
}

// Also declines a request, or takes back one you sent.
export async function removeFriend(username: string) {
  await call("DELETE", `/api/friends/${username}`);
}

export async function listFriendsEvents(username: string): Promise<FriendsEvent[]> {
  return (await call("GET", `/api/people/${encodeURIComponent(username)}/events`)).json();
}

// When you and these friends are all free. It never says who is busy, or with what.
export async function findFreeTimes(search: {
  usernames: string[];
  minutes: number; // how long you need
  start: string; // look between these two, like "2027-01-08T09:00"
  end: string;
  dayStart: string; // and only at this time of day, like "09:00"
  dayEnd: string;
}): Promise<FreeTime[]> {
  return (await (await call("POST", "/api/free", search)).json()).free;
}

// The one group that every event shared with "selected" uses.
export async function listSelectedFriends(): Promise<Person[]> {
  return (await call("GET", "/api/me/selected-friends")).json();
}

export async function saveSelectedFriends(usernames: string[]) {
  await call("PUT", "/api/me/selected-friends", { usernames });
}

// The invites you've been sent, including ones you've answered.
export async function listInvites(): Promise<Invite[]> {
  return (await call("GET", "/api/invites")).json();
}

// Puts the event in your calendar. The id is the one in the invite.
export async function acceptInvite(eventId: string) {
  await call("POST", `/api/invites/${encodeURIComponent(eventId)}/accept`);
}

// Works after accepting too, and takes the event out of your calendar.
export async function declineInvite(eventId: string) {
  await call("POST", `/api/invites/${encodeURIComponent(eventId)}/decline`);
}

// Works for events you made and ones you were invited to.
export async function listGuests(eventId: string): Promise<Guest[]> {
  return (await call("GET", `/api/events/${encodeURIComponent(eventId)}/invites`)).json();
}

// Anyone already invited keeps their answer.
export async function sendInvites(eventId: string, usernames: string[]) {
  await call("POST", `/api/events/${encodeURIComponent(eventId)}/invites`, { usernames });
}

export async function takeBackInvite(eventId: string, username: string) {
  try {
    await call("DELETE", `/api/events/${encodeURIComponent(eventId)}/invites/${username}`);
  } catch (error) {
    // It's fine if the invite has already gone.
    if (!(error instanceof RequestError && error.status === 404)) throw error;
  }
}

// Python keeps you logged in with a cookie the browser looks after by itself.
export async function getMe(): Promise<User | null> {
  try {
    return await (await call("GET", "/api/me")).json();
  } catch (error) {
    if (isLoggedOut(error)) return null;
    throw error;
  }
}

export function isLoggedOut(error: unknown) {
  return error instanceof RequestError && error.status === 401;
}

export async function signUp(account: {
  email: string;
  username: string;
  password: string;
}): Promise<User> {
  return (await call("POST", "/api/accounts", account)).json();
}

export async function logIn(login: { email: string; password: string }): Promise<User> {
  return (await call("POST", "/api/login", login)).json();
}

export async function logOut() {
  await call("POST", "/api/logout");
}

export async function verifyEmail(code: string): Promise<User> {
  return (await call("POST", "/api/verify", { code })).json();
}

export async function sendVerifyCode() {
  await call("POST", "/api/verify/send");
}

export async function sendResetCode(email: string) {
  await call("POST", "/api/password/forgot", { email });
}

export async function saveHome(place: Place): Promise<User> {
  return (await call("PUT", "/api/me/home", place)).json();
}

export async function removeHome() {
  await call("DELETE", "/api/me/home");
}

export async function savePicture(picture: Picture): Promise<User> {
  return (await call("PUT", "/api/me/picture", picture)).json();
}

// Only send the ones that changed.
export async function saveAccountSettings(change: Partial<AccountSettings>) {
  await call("PATCH", "/api/me/settings", change);
}

// Logs them in as well.
export async function resetPassword(reset: {
  email: string;
  code: string;
  password: string;
}): Promise<User> {
  return (await call("POST", "/api/password/reset", reset)).json();
}

class RequestError extends Error {
  constructor(
    message: string,
    readonly status?: number, // missing when the backend didn't answer
  ) {
    super(message);
  }
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong.";
}

async function call(method: string, path: string, body?: unknown) {
  const response = await fetch(path, {
    method,
    cache: "no-store", // the browser must not keep one person's events for the next
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => null);

  if (response?.ok) return response;

  // Python explains errors in "detail": either text or a list of problems.
  const detail = (await response?.json().catch(() => null))?.detail;
  const reason = Array.isArray(detail) ? detail[0]?.msg : detail;
  throw new RequestError(
    reason?.replace("Value error, ", "") ??
      "The backend isn't responding. Check that it's running, then try again.",
    response?.status,
  );
}
