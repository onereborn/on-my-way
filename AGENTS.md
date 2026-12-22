# OnMyWay team rules

Two people work on this repo, each with their own AI assistant. These rules stop the work clashing.

## Before editing
- Read `ROADMAP.md` at the start of every task and follow it. Say which step the task belongs to, and warn your person if it isn't on the roadmap or skips ahead.
- Run `git fetch` and `git status`. Never edit on `main`: start a new branch from the latest `origin/main`.
- Run `git branch -r` and check whether the other person's branch already changes the files you need.
- One feature per branch, and only one person on a branch.

## Who owns what
| Person | Files |
|---|---|
| onereborn (Python) | `backend/` |
| c0dksq (TypeScript) | `app/`, `public/` |
| Shared | `app/types.ts`, `package.json`, `next.config.ts`, `README.md`, `ROADMAP.md`, this file |

- Only edit files owned by the person you are working for. If you need a change elsewhere, stop and ask them.
- Agree with the other person before changing a shared file, and merge that change on its own.

## How the two parts connect
- `app/` is the Next.js website (port 3000). `backend/` is a FastAPI app (port 8000).
- Leave-by times, clash warnings and traffic are worked out in Python, not in TypeScript.
- The website calls paths starting with `/api/`, and `next.config.ts` passes them to Python. Do not add Next.js routes under `app/api/`.
- `app/types.ts` is the agreed shape of an event. Python models must use the same field names.

## How to work
- Keep changes small. Read only the files you need, and do not add packages without asking.
- Before a pull request, run `npm run lint` and `npm run build` for website changes, and check the backend starts for Python changes.
- Never force-push, delete a branch or merge to `main` unless your person asks.
- Do not merge any `claude/...` branch.
- Do not add AI co-author or "Generated with" lines to commits or pull requests.
- Never commit API keys. They go in `.env.local`.

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->
