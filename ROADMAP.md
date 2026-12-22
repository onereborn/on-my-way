# OnMyWay roadmap

The shared plan for the front end (c0dksq, `app/`) and the back end (onereborn, `backend/`).

## How to use this
1. Pull `main` and read this file before starting anything.
2. Work on the first step that isn't finished. Don't skip ahead without telling the other person.
3. Agree what the website sends and what Python returns before building it, and write it in the table below.
4. The back end merges first. The front end designs with made-up data, then connects.
5. Tick your own boxes in the same branch as the work.
6. A step is finished when its **Works when** test passes on both computers.

## How the two halves talk
The website calls addresses starting with `/api/`, never `localhost:8000`. Times look like `2027-01-08T09:00`, in local time with no time zone.

| Address | Send | Get back | Status |
|---|---|---|---|
| `GET /api/health` | nothing | `{ "status": "ok" }` | Ready |
| `POST /api/leave-by` | one event | `{ "leaveBy": "2027-01-08T08:30" }` | Ready |
| `POST /api/clashes` | a list of events, each with an `end` time | `{ "clashes": [{ "firstId", "secondId", "minutesShort", "message" }] }` | Ready |
| `GET /api/events` | nothing | a list of saved events | Planned |
| `POST /api/events` | one new event | the saved event | Planned |
| `DELETE /api/events/{id}` | nothing | nothing | Planned |

Planned addresses don't exist yet and may change. Only connect to ones marked Ready.

## Step 1: Show a real leave-by time
- [x] onereborn: leave-by endpoint
- [x] c0dksq: event card with made-up data
- [ ] c0dksq: get the Python back end running, using the README
- [ ] c0dksq: get the card's time from `/api/leave-by`
- [ ] c0dksq: show a clear message if the back end isn't running

**Works when:** changing the sample event's travel time changes the time on the card.

## Step 2: Warn about clashes
- [x] onereborn: clashes endpoint
- [ ] Both: agree to add `end` to `app/types.ts`
- [ ] c0dksq: show each clash message as a warning

**Works when:** two events that are too close together show a warning.

## Step 3: Add and save events
- [ ] Both: agree the events addresses in the table
- [ ] onereborn: save, list and delete events
- [ ] c0dksq: form for adding an event
- [ ] c0dksq: list the day's events in time order, with a delete button

**Works when:** an event you add is still there after refreshing the page.

**This is the version to demo if time runs out.**

## Step 4: Real travel times
- [ ] Both: choose a maps service and check its free limits
- [ ] onereborn: work out travel time from the places and traffic
- [ ] c0dksq: map of the day's stops

**Works when:** the leave-by time changes with the place and the traffic.

## Step 5: Get ready to present
- [ ] Both: stop adding features and fix bugs
- [ ] Both: put the app online, or practice running it on one laptop
- [ ] Both: practice the demo from start to finish twice

## Ideas for later
Syllabus import, community events map, weather, step-free routes, "I arrived" messages.
