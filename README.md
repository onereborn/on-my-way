# OnMyWay

**A calendar that tells you when to leave, not just when things start.**

![OnMyWay showing when to leave for a study group, the route on a map, who's going, and the trip to football practice after it](docs/screenshot.jpg)

We're students, and most days we're moving between classes, work, clubs and friends. It's easy to forget how long it takes to get from one to the next, and some people are late all the time because of it. OnMyWay is our way of helping them.

**Try it at [onmyway.deployxa.online](https://onmyway.deployxa.online).**

We're making it for [Cosmo Hacks 2026](https://cosmohacks.devpost.com/), where the theme is Tech for Student & Community Life.

## What it does

Add an event and search for the place. OnMyWay finds the route and counts down to when you need to leave. You can switch between walking, biking and driving, and driving times allow for usual traffic and parking.

The route starts from home. If you let it use your location, it starts from wherever you are instead, and the time to leave changes as you move. When you have one event after another, it shows how long it takes to get from the first to the second.

<img src="docs/phone.jpg" alt="OnMyWay on a phone in dark mode" width="260">

It also:

- warns you if there isn't enough time to get from one event to the next
- reminds you in the app when it's nearly time to go
- lets you pick an emoji as your picture
- has a dark mode
- lets you change the colours, the clock, and km or miles, and keeps them the same on all your devices

### With friends

Add friends by username and invite them to your events. Everyone who's invited can see who's going, and when someone says yes, the event goes in their calendar too.

If you can't find a time to meet, "When are we all free?" can do it for you. Pick some friends and how long you need, and it shows the times that work for all of you. You can make an event from any of them.

You can also open a friend's calendar to see when they're busy. For each of your own events, you choose who can see what it is: nobody, all your friends, or a group you pick. Your other friends just see "Busy", and people who aren't your friends can't see your calendar at all.

![A friend's calendar, with one private event that only says "Busy"](docs/friend.jpg)

## What's next

These work in the back end, and we're adding them to the website next.

### Getting there

- showing when you'll arrive and how far you've got, once you've left
- picking another way to go, like when a road is blocked
- bus and train times
- rain warnings when you're walking or biking
- phone notifications when it's time to leave, if you turn them on
- how often you're on time, and which trips make you late

### Your calendar

- events that repeat every week, with weeks you can skip, like half term
- your class timetable, from a calendar file or a link that keeps it up to date
- deadlines, like homework, that you can share with friends on the same course
- seeing your events in Google or Apple Calendar
- event types, like class, work and social, and notes, like what to bring

### Meeting up

- telling everyone you're on your way or running late
- saving a group of friends, like your football team, to invite them together
- inviting people to every week of a weekly event at once
- invite links, so anyone in a group chat can join
- voting on a time or place
- finding somewhere to meet that's about the same trip for everyone
- sharing lifts, with who's driving and who needs a seat

### Your account

- blocking or reporting someone
- downloading everything saved about you
- changing your account details, or deleting your account

Our [roadmap](https://github.com/onereborn/on-my-way/issues/11) has the full list.

## How it's built

The website is in `app/`. It uses Next.js, React, TypeScript and Tailwind CSS, with Leaflet and MapLibre for the map.

The back end is in `backend/`. It's written in Python with FastAPI and SQLite, and it's the part that finds places, gets the travel time and works out when you should leave. It also looks after accounts, friends, invites and notifications. Place searches and most directions are saved for a month, so it doesn't keep asking the map services the same thing.

## Run it yourself

You need [Git](https://git-scm.com/downloads), [Node.js](https://nodejs.org) (LTS) and [Python 3.12](https://www.python.org/downloads/).

### Windows (PowerShell)

Download it and set it up:

```powershell
git clone https://github.com/onereborn/on-my-way.git
cd on-my-way
npm.cmd install
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Start the back end:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --port 8000
```

Start the website in a second terminal, from the same folder:

```powershell
npm.cmd run dev
```

<details>
<summary><b>macOS and Linux</b></summary>

Download it and set it up:

```bash
git clone https://github.com/onereborn/on-my-way.git
cd on-my-way
npm install
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
```

Start the back end:

```bash
backend/.venv/bin/python -m uvicorn main:app --app-dir backend --port 8000
```

Start the website in a second terminal, from the same folder:

```bash
npm run dev
```

</details>

Then open http://localhost:3000 and sign up. Your 6-digit email code shows up in the back end's terminal, so you don't need to set up an email.

You can also try the back end by itself at http://localhost:8000/docs.

### Sending real emails (optional)

If you want the codes to arrive by email, make a file called `.env.local` in the project folder. Put in a Gmail address and an [app password](https://myaccount.google.com/apppasswords) for it. Git ignores this file, so it won't get uploaded. If someone gets reported, the report goes to this address too.

```text
EMAIL_ADDRESS=you@gmail.com
EMAIL_APP_PASSWORD=your-app-password
```

## Team

- [onereborn](https://github.com/onereborn): back end
- [c0dksq](https://github.com/c0dksq): design and front end

## Credits

The places and routes come from [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, through [Nominatim](https://nominatim.org) and the [FOSSGIS routing service](https://routing.openstreetmap.de). The map itself is from [OpenFreeMap](https://openfreemap.org). Usual traffic is based on the [TomTom Traffic Index](https://www.tomtom.com/traffic-index/).

Bus and train times come from [Transitous](https://transitous.org) and [its sources](https://transitous.org/sources/). Rain forecasts are from [Open-Meteo](https://open-meteo.com/).

## License

[MIT](LICENSE)
