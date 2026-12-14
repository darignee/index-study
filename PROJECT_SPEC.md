# Index — Student Productivity and Academic Management System

Web-based student productivity platform for managing academic responsibilities, building
consistent study habits, organizing schedules, and monitoring academic progress in one place.

**Stack:** Python · Flask · SQLite · SQLAlchemy · HTML · CSS · JavaScript · Bootstrap

---

## 1. System Features

### 01. User Management
- User registration
- Secure login and logout
- Individual student accounts

### 02. Dashboard
- Overview of daily activities
- Upcoming classes
- Pending tasks
- Current study streak
- Weekly study-hour summary

### 03. Study Timer and Pomodoro
- Start, pause, resume, reset timer
- Customizable study and break durations
- Automatic break notifications
- Save completed study sessions only (paused time excluded)

### 04. Study-Hour Tracker and Streaks
- Track daily study hours
- Record manual study hours
- Three-day qualification (3 consecutive days of >= 1 hour)
- Maintain streak with >= 1 hour daily
- Track current and longest streak

### 05. Class Schedule
- Add courses and class schedules
- Instructor and classroom
- Class days and times
- Weekly timetable view

### 06. To-Do List and Priorities
- Create, edit, delete tasks
- Assign tasks to courses
- Set deadlines
- Priorities: red / orange / green
- Highest-priority tasks pinned automatically
- Completed vs. pending tracking

### 07. Course Organizer
- Add and manage courses
- Course names and codes
- Module and learning-material links
- Resources organized by subject

### 08. Flashcards
- Question-and-answer cards
- Organized by course
- Flip to reveal answer
- Edit and delete cards

### 09. Self-Assessment Quizzes
- Quizzes per course
- Multiple-choice questions
- Automatic scoring
- Show correct answers
- Save previous results

### 10. Advanced Weekly Analytics
- Weekly study-hour graphs
- Daily productivity breakdown
- Average study hours
- Most productive day
- Weekly study goal progress
- Study consistency statistics

### 11. Reminders and Notifications
- Upcoming assignment reminders
- Class schedule notifications
- Study and break reminders
- Deadline alerts
- Notification center

---

## 2. DSA Implementation Map

| DSA concept | Application |
|---|---|
| Lists | Store study sessions and tasks |
| Dictionaries | Organize and retrieve course information |
| Priority Queue (Heap) | Arrange tasks by priority and deadline |
| Sets | Track unique study dates |
| Sorting algorithm | Arrange tasks by urgency |
| Streak calculation algorithm | Determine consecutive study days |

Each structure must serve a real purpose and be explainable by the group.
Do not force structures that add no value.

---

## 3. Development Rules / Business Logic

1. **Streaks** — Qualify after 3 consecutive days of >= 1 hour; afterwards each day
   requires >= 1 hour to maintain the streak.
2. **Timer** — Only completed sessions are saved; paused time never counts.
3. **Task ordering** — Sort by priority first, then nearest deadline when priorities tie.
4. **Analytics** — Computed from actual saved study sessions, never sample values.
5. **Reminders** — Generated from saved class schedules and task deadlines.
6. **Security** — Passwords stored hashed, never in plain text.

---

## 4. Development Order

| Stage | Focus |
|---|---|
| 1 | Flask setup, SQLite database, registration and login |
| 2 | Course organizer and dashboard |
| 3 | Class schedule and to-do list |
| 4 | Study timer, tracker, and streaks |
| 5 | Flashcards and quizzes |
| 6 | Weekly analytics |
| 7 | Reminders and notifications |
| 8 | Testing, debugging, documentation |

---

## 5. Proposed Project Layout

```
index/
├── app/
│   ├── __init__.py          # app factory
│   ├── models.py            # SQLAlchemy models
│   ├── routes/
│   │   ├── auth.py
│   │   ├── dashboard.py
│   │   ├── courses.py
│   │   ├── schedule.py
│   │   ├── tasks.py
│   │   ├── timer.py
│   │   ├── flashcards.py
│   │   ├── quizzes.py
│   │   ├── analytics.py
│   │   └── notifications.py
│   ├── dsa/
│   │   ├── priority_queue.py
│   │   ├── sorters.py
│   │   └── streaks.py
│   ├── templates/
│   └── static/
├── config.py
├── run.py
├── requirements.txt
└── tests/
```
