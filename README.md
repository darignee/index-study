# Index

An academic workspace for students, built with Flask, SQLite and SQLAlchemy. Courses,
schedules, tasks, a study timer, flashcards and quizzes, a calendar, assignments and
exams, notes, daily study goals, focus mode, exam practice, a grade calculator and
weekly analytics live in one interface. See [`PROJECT_SPEC.md`](PROJECT_SPEC.md) for the
feature list, DSA mapping and business rules.

**Current state:** complete. Accounts, the seven navigation groups, the global study
timer, themes, synthesized alarm/ambient/background-music audio, the public landing page
and all academic planning tools are implemented and covered by the test suite.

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
./venv/bin/python -m unittest discover -s tests -v
```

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
  models.py               Users, courses, schedule, tasks, sessions, quizzes,
                          calendar events, assessments, notes, goals, practice
                          exams and grade records
  schema.py               Additive SQLite column upgrades
  services.py             Streaks, analytics, upcoming classes, task ordering, trash
  academics.py            Academic counts, countdowns, goal progress and grades
  rich_text.py            Allow-list sanitizer for the notes editor
  appearance.py           Theme, alarm, ambient, music and course-color constants
  security.py             Session-based CSRF tokens
  routes/
    auth.py               Register, login, logout
    main.py               Landing page, dashboard
    settings.py           Theme, nickname, audio/music and weekly-goal preferences
    courses.py            Courses, resources and file uploads
    schedule.py           Weekly timetable and multi-day meeting creation
    tasks.py              Tasks, subtasks, soft delete, restore and purge
    calendar.py           Month/week/day calendar and personal events
    assignments.py        Assignments, exams and linked tasks
    notes.py              Notes, search, autosave and Recently Deleted
    goals.py              Daily study goals and history
    focus.py              Distraction-free focus workspace
    practice.py           Practice exams copied from quiz questions
    grades.py             Weighted/points grade calculator
    timer.py              Timer page and session-completion API
    flashcards.py         Flashcards, quizzes, attempts and history
    analytics.py          Weekly statistics, goals and chart selection
  templates/
    base.html             Document shell, theme attribute, audio config
    _macros.html          Brand, flashes, priority and course helpers
    app.html              Top-nav shell, profile menu, global timer widget
    auth/                 Login and registration
    main/                 Landing page and dashboard
    sections/             One template per section
  static/
    css/style.css         Design system and theme variables
    css/features.css      Calendar, notes, grades, practice and focus styles
    js/app.js             Forms, flashcards, review tracking, quiz builder
    js/timer.js           Global timer, alarm sequencing, session saving
    js/audio.js           Synthesized alarm, ambient and background music
    js/notes.js           Notes toolbar and autosave
    js/practice.js        One-question-at-a-time practice flow
    js/focus.js           Focus task, course and duration helpers
    img/logo.svg          Compass-and-needle "Index" mark
tests/
  test_auth.py            Registration, login, logout, protected routes
  test_sections.py        Every section route and navigation state
  test_features.py        CRUD, soft delete, timer, quizzes, preferences, analytics
  test_academic_features.py
                          Calendar, subtasks, notes, goals, practice and grades
```

## Sections

| Group | URL | Purpose |
|---|---|---|
| Dashboard | `/dashboard` | Greeting, classes, pending work, deadlines and daily goals |
| Courses | `/courses/` | Courses, resources, and centralised course pages |
| Calendar | `/calendar/` | Month, week and day views with classes and deadlines |
| Schedule | `/schedule/` | Multi-day timetable and class details |
| Tasks | `/tasks/` | Priorities, subtasks, completion and Recently Deleted |
| Study Tools | `/assignments/` | Assignments and exams, notes, timer, quizzes, practice and focus |
| Progress | `/goals/` | Study goals, analytics, grade calculator and target estimates |

Study Tools contains Assignments & Exams, Notes, Timer, Quizzes, Exam Practice and Focus
Mode. Progress contains Study Goals, Analytics and the Grade Calculator. Every section is
reachable from the top navigation in any order; there is no sequential or stage-based
flow. Section URLs end in a trailing slash.

## Themes and audio

- Six themes &mdash; Mono, Graphite, Ocean, Forest, Clay and Plum &mdash; set CSS
  variables on `html[data-theme]`. The profile menu switches them and the choice is
  stored per account.
- Courses use eight fixed accent colors.
- Alarm and ambient sounds are synthesized with the Web Audio API, so no media files
  ship with the app. Volumes, mute and sound choice persist per account.
- Ambient sound continues across section navigation while a timer runs. When a session
  ends, ambient sound stops before the alarm begins and never overlaps it.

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
