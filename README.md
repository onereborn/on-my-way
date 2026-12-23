# OnMyWay

**The calendar that gets you there on time.**

OnMyWay is a calendar for students. It works out how long it takes to get to your next event, tells you when to leave, and warns you when there isn't enough time to get from one event to another.

![OnMyWay showing when to leave for a study group, with the route on a map](docs/screenshot.jpg)

Made for [Cosmo Hacks 2026](https://cosmohacks.devpost.com/), where the theme is **Tech for Student & Community Life**.

## Why we made it

Students spend the day moving between classes, work, clubs and friends. A normal calendar tells you when something starts, but not when to set off, so it's easy to end up late. OnMyWay works that out for you.

## Features

- **Leave-by times:** a countdown to when you need to set off, based on the real route
- **Map:** the way to your next event, whether you walk, bike or drive
- **Clash warnings:** a warning when two events are too close together to get between them
- **Alerts:** a reminder in the app when it's nearly time to leave
- **Calendar:** a month view where you can add, edit and delete events, with a search for places
- **Accounts:** a private calendar, with email confirmation and password reset
- **Settings:** your usual starting place, how you travel, colours, and time and distance units

### Coming next

- Friends, profile pictures and weekly repeating events, which the back end can already do
- Choosing which friends can see each event
- Inviting friends to events
- "When are we all free?", to find a time that suits everyone

Our [roadmap](https://github.com/onereborn/on-my-way/issues/11) shows what we're working on now.

## How it works

```mermaid
flowchart LR
    website["Website<br>Next.js"] -->|/api| backend["Back end<br>FastAPI"]
    backend --> database[("Database<br>SQLite")]
    backend --> maps["Places and routes<br>OpenStreetMap"]
```

The website shows the calendar and the map. The back end does the thinking: it finds places, gets the real travel time, and works out leave-by times and clashes.

| Part | Built with |
|---|---|
| Website | Next.js, React, TypeScript, Tailwind CSS |
| Map | Leaflet, MapLibre |
| Back end | Python, FastAPI, SQLite |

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

To see everything the back end can do, open http://localhost:8000/docs.

### Sending real emails (optional)

To send the codes by email, make a file called `.env.local` in the project folder with a Gmail address and an [app password](https://myaccount.google.com/apppasswords). Git ignores this file, so it stays private.

```text
EMAIL_ADDRESS=you@gmail.com
EMAIL_APP_PASSWORD=your-app-password
```

## Project layout

| Folder | What's in it |
|---|---|
| `app/` | The website |
| `backend/` | The Python back end |
| `public/` | Logos |

## Team

- [onereborn](https://github.com/onereborn): back end
- [c0dksq](https://github.com/c0dksq): design and front end

## Credits

Places and routes come from [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, using [Nominatim](https://nominatim.org) and the [FOSSGIS routing service](https://routing.openstreetmap.de). Map tiles are from [OpenFreeMap](https://openfreemap.org).

## License

[MIT](LICENSE)
