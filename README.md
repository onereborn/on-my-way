# OnMyWay

**The calendar that gets you there on time.**

A normal calendar tells you when something starts. OnMyWay tells you when to leave and how to get there.

We're making it for [Cosmo Hacks 2026](https://cosmohacks.devpost.com/), where the theme is **Tech for Student & Community Life**. Students spend the day moving between classes, work, clubs and friends, and it's easy to forget how long it takes to get from one to the next. Some people are late all the time and struggle to manage their time. OnMyWay is our way of helping them.

## What it does

- **Leave-by times:** see when to set off for your next event, with time to get ready included
- **Clash warnings:** find out when there isn't enough time to get from one event to another
- **Calendar:** add events, see them on a month view, and delete them

## What we're working on

- Searching for a place when you add an event
- A map that shows where to go and the route to get there
- Leave-by times worked out from the real route, whether you walk, bike or drive
- Friends and invites

The back end can already find places and work out routes. We're connecting them to the website next.

## Run it yourself

You need [Git](https://git-scm.com/downloads), [Node.js](https://nodejs.org) (LTS) and Python 3.12. These commands are for PowerShell on Windows.

**1. Download it and set it up (once):**

```powershell
git clone https://github.com/onereborn/on-my-way.git
cd on-my-way
npm.cmd install
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

**2. Start the back end:**

```powershell
backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload --reload-dir backend --port 8000
```

**3. Start the website in a second terminal:**

```powershell
npm.cmd run dev
```

Then open http://localhost:3000. You can try the back end by itself at http://localhost:8000/docs.

## Built with

- **Website:** Next.js, React, TypeScript and Tailwind CSS
- **Back end:** Python, FastAPI and SQLite
- **Places and routes:** data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors

## How we used AI

We used Claude to help with the programming as we are only students. We used it to help debug and for research as well as writing small aspects of code we couldn't ourselves. However we understand where it was used and what it has done.  

## Team

- [onereborn](https://github.com/onereborn): back end
- [c0dksq](https://github.com/c0dksq): design and front end

## License

[MIT](LICENSE)
