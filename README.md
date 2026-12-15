# Index

An academic workspace for students, built with Flask, SQLite and SQLAlchemy. Courses,
class schedules, one merged Tasks list for to-dos, assignments and exams, notes,
flashcards and quizzes, a Pomodoro Focus Mode, a calendar, daily study goals, weekly
analytics and Recently Deleted live in one interface. Project documentation, diagrams and
defense materials are kept in the local `docs/` folder.

**Current state:** complete. Accounts, the top navigation and Study Tools / Progress
menus, themes, the alarm sound engine, the public landing page and all academic
planning tools are implemented and covered by the 46-test suite.

---

## Requirements

- Python 3.10 or newer
- pip

## Quick start on this machine

The virtual environment already exists at `./venv` (Python 3.12, created with `uv`).
Dependencies are installed, so you can run the app directly:

```bash
./venv/bin/python run.py
```

`uv` lives at `~/.local/bin/uv`; add `~/.local/bin` to your `PATH` if you want the
`uv` and `uvx` commands available in new shells.

## Sample data

A new database starts empty. To add a demo account with courses, tasks, a schedule,
study sessions, flashcards, a quiz, notes, a daily goal and a calendar event:

```bash
./venv/bin/python seed.py
```

That creates `demo@index.local` with the password `index1234`. Run it again with
`--reset` to rebuild only the demo account's records; other accounts are never
touched.

```bash
./venv/bin/python seed.py --reset
```

## Setup from scratch (another machine)

```bash
# 1. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the app
python run.py
```

Then open <http://127.0.0.1:5000>.

The SQLite database is created automatically at `instance/studysync.db` on the first
run. The file keeps its original name so existing accounts and stored data survive the
rebrand. Delete it to reset all data.

## Tests

```bash
PYTHONPATH=. ./venv/bin/pytest -q tests
```

Expected: `46 passed`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | dev-only fallback | Signs session cookies &mdash; set this in production |
| `DATABASE_URL` | `sqlite:///studysync.db` | Database connection string |

## Project layout

```
config.py                 App configuration (base + testing)
run.py                    Development entry point
app/
  __init__.py             App factory, blueprint registration, context globals
  extensions.py           SQLAlchemy and Flask-Login instances
  models.py               15 tables: users, courses, resources, schedule, merged
                          tasks, sessions, flashcards, quizzes, subtasks, events,
                          notes, reviews and goals
  schema.py               Additive SQLite column upgrades
  services.py             Streaks, analytics, upcoming classes, task ordering, trash
  academics.py            Task kinds/statuses, requirement counts, goal progress
  rich_text.py            Allow-list sanitizer for the notes editor
  appearance.py           Theme, alarm and course-color constants
  security.py             Session-based CSRF tokens
  routes/
    auth.py               Register, login, logout
    main.py               Landing page, dashboard, health check
    settings.py           Theme, nickname, alarm and weekly-goal preferences
    courses.py            Courses, resources and file uploads
    schedule.py           Weekly timetable and multi-day meeting creation
    tasks.py              Merged tasks/assignments/exams, subtasks, search, soft delete
    calendar.py           Month/week/day calendar and personal events
    notes.py              Notes, search, autosave, favorites and Recently Deleted
    goals.py              Daily study goals and history
    focus.py              Pomodoro Focus Mode page, session save and manual log
    flashcards.py         Flashcards, quizzes, attempts and history
    analytics.py          Weekly statistics, goals and chart selection
    trash.py              Recently Deleted restore, purge and clear
  templates/
    base.html             Document shell, theme attribute, alarm config
    _macros.html          Brand, flashes, priority and course helpers
    app.html              Top-nav shell and profile menu
    auth/                 Login and registration
    main/                 Landing page and dashboard
    sections/             One template per section
  static/
    css/style.css         Design system and theme variables
    css/features.css      Focus/Pomodoro, calendar, notes and goal styles
    js/app.js             Forms, flashcards, review tracking, quiz builder
    js/focus.js           Pomodoro engine, cycle, context, session saving, alarm UI
    js/audio.js           Synthesized alarm sound only
    js/notes.js           Notes toolbar and autosave
    js/analytics.js       Weekly analytics charts
    img/logo.png          Index logo
tests/
  test_auth.py            Registration, login, logout, protected routes
  test_sections.py        Every section route, Focus-only nav and rendering checks
  test_features.py        CRUD, soft delete, quizzes, preferences, analytics
  test_academic_features.py
                          Calendar, subtasks, notes, goals and merged tasks
  test_errors.py          Styled error pages, CSRF and seed idempotency
docs/                     Documentation, defense guides, diagrams and deliverables
```

## Sections

| Group | URL | Purpose |
|---|---|---|
| Dashboard | `/dashboard` | Greeting, classes, pending work, deadlines, goals and the Focus Mode CTA |
| Courses | `/courses/` | Courses, resources, and centralised course pages |
| Calendar | `/calendar/` | Month, week and day views with classes and deadlines |
| Schedule | `/schedule/` | Multi-day timetable and class details |
| Tasks | `/tasks/` | One list for to-dos, assignments, quizzes, exams, projects and more |
| Study Tools | `/notes/`, `/quizzes/`, `/focus/` | Notes, flashcards/quizzes and Pomodoro Focus Mode |
| Progress | `/goals/`, `/analytics/` | Daily study goals and weekly analytics |

Recently Deleted and Profile settings are in the profile menu. Every section is
reachable from the top navigation in any order; there is no sequential or stage-based
flow. Section URLs end in a trailing slash.

## Focus Mode

Focus Mode is the Pomodoro timer, opened from the dashboard's main button or Study
Tools. Before starting you can set focus minutes (default 25), short break (default 5),
long break (default 15) and how many focus sessions run before a long break (default
4), then pick a task and/or course. The timer moves through focus → short break, and
after the configured number of focus blocks a long break, then repeats. Only completed
focus sessions are saved (to `/focus/complete`); breaks are never saved. A manual log
lets you record study minutes by hand.

There is no separate Timer page and no background music or background sound. The only
audio feature is the alarm, which plays when a focus session completes.

## Themes and audio

- Six themes &mdash; Mono, Graphite, Ocean, Forest, Clay and Plum &mdash; set CSS
  variables on `html[data-theme]`. The profile menu switches them and the choice is
  stored per account.
- Courses use eight fixed accent colors.
- The alarm is synthesized with the Web Audio API, so no media files ship with the app.
  The alarm choice, volume, mute flag and selected task/course persist per account.

## Design system

- Inter typeface, tight heading tracking, consistent radii and spacing.
- Theme-driven CSS variables for canvas, surface, ink, lines and accent.
- Horizontal top navigation on desktop, collapsing at the Bootstrap `md` breakpoint.
- All forms, cards, buttons and empty states share the same component styles.

## Security notes

- Passwords are hashed with Werkzeug's scrypt implementation; plain text is never stored.
- Every POST form carries a per-session CSRF token compared in constant time.
- `?next=` redirects are restricted to relative paths.
- Session cookies are `HttpOnly` and `SameSite=Lax`.
- Logout clears the remember-me cookie as well as the session.
