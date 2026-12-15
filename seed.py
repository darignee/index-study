"""Create a demo account and sample records for Index.

    python seed.py            # create the demo data if it is missing
    python seed.py --reset    # rebuild only the demo account's records

Every query is filtered by the demo user id, so other accounts and their data
are never touched. The demo login is printed when the script finishes.

Run this after the app has created the schema (any normal start does that), or
on a brand-new machine to populate the database for a demonstration.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta

from app import create_app
from app.extensions import db
from app.models import (
    CalendarEvent,
    ClassSchedule,
    Course,
    CourseResource,
    Flashcard,
    FlashcardReview,
    Note,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    StudyGoal,
    StudySession,
    Subtask,
    Task,
    User,
)

DEMO_NAME = "Demo Student"
DEMO_EMAIL = "demo@index.local"
DEMO_PASSWORD = "index1234"


def _clear_demo(user: User) -> None:
    """Delete only the demo account's rows, children first."""

    def drop(model, *criteria) -> None:
        for row in model.query.filter(*criteria).all():
            db.session.delete(row)

    course_ids = [row.id for row in Course.query.filter_by(user_id=user.id)]
    task_ids = [row.id for row in Task.query.filter_by(user_id=user.id)]
    quiz_ids = (
        [row.id for row in Quiz.query.filter(Quiz.course_id.in_(course_ids))]
        if course_ids
        else []
    )

    drop(FlashcardReview, FlashcardReview.user_id == user.id)
    drop(QuizAttempt, QuizAttempt.user_id == user.id)
    if quiz_ids:
        drop(QuizQuestion, QuizQuestion.quiz_id.in_(quiz_ids))
        drop(Quiz, Quiz.id.in_(quiz_ids))
    if task_ids:
        drop(Subtask, Subtask.task_id.in_(task_ids))
    drop(StudyGoal, StudyGoal.user_id == user.id)
    drop(CalendarEvent, CalendarEvent.user_id == user.id)
    drop(Note, Note.user_id == user.id)
    drop(StudySession, StudySession.user_id == user.id)
    drop(Task, Task.user_id == user.id)
    if course_ids:
        drop(Flashcard, Flashcard.course_id.in_(course_ids))
        drop(CourseResource, CourseResource.course_id.in_(course_ids))
        drop(ClassSchedule, ClassSchedule.course_id.in_(course_ids))
        drop(Course, Course.id.in_(course_ids))
    db.session.flush()


def _populate(user: User) -> None:
    """Insert a small, realistic week of student data."""
    today = date.today()
    now = datetime.now()

    courses: dict[str, Course] = {}
    for name, code, color in (
        ("Data Structures and Algorithms", "DSA 301", "#7e22ce"),
        ("Computer Programming 1", "CS 101", "#1d4ed8"),
        ("Discrete Mathematics", "MATH 201", "#15803d"),
        ("Technical Writing", "GE 104", "#b45309"),
    ):
        course = Course(user_id=user.id, name=name, code=code, color=color)
        db.session.add(course)
        courses[code] = course
    db.session.flush()

    dsa = courses["DSA 301"]
    cs = courses["CS 101"]
    math = courses["MATH 201"]
    ge = courses["GE 104"]

    # Course materials: one link per course is enough to show the feature.
    db.session.add_all(
        [
            CourseResource(
                course_id=dsa.id,
                title="Course syllabus",
                kind="link",
                link_url="https://example.edu/dsa-301/syllabus",
            ),
            CourseResource(
                course_id=cs.id,
                title="Python documentation",
                kind="link",
                link_url="https://docs.python.org/3/",
            ),
        ]
    )

    # Weekly timetable: Monday, Tuesday and Thursday.
    db.session.add_all(
        [
            ClassSchedule(
                user_id=user.id,
                course_id=dsa.id,
                day_of_week=0,
                start_time=time(9, 0),
                end_time=time(10, 30),
                instructor="Prof. Reyes",
                room="Room 204",
            ),
            ClassSchedule(
                user_id=user.id,
                course_id=cs.id,
                day_of_week=1,
                start_time=time(13, 0),
                end_time=time(14, 30),
                instructor="Prof. Cruz",
                room="Lab 3",
            ),
            ClassSchedule(
                user_id=user.id,
                course_id=math.id,
                day_of_week=3,
                start_time=time(8, 0),
                end_time=time(9, 30),
                instructor="Prof. Lim",
                room="Room 112",
            ),
        ]
    )

    # Tasks: one overdue, one completed, the rest upcoming.
    project_task = Task(
        user_id=user.id,
        course_id=dsa.id,
        title="Finish the DSA project flowchart",
        description="Draw the system, authentication and CRUD diagrams.",
        deadline=now + timedelta(days=1, hours=3),
        priority="high",
    )
    reading_task = Task(
        user_id=user.id,
        course_id=dsa.id,
        title="Read Chapter 4: Stacks and Queues",
        deadline=now + timedelta(days=3),
        priority="medium",
    )
    math_task = Task(
        user_id=user.id,
        course_id=math.id,
        title="Problem set 3",
        description="Counting principles, questions 1 to 10.",
        deadline=now - timedelta(days=1),
        priority="high",
    )
    lab_task = Task(
        user_id=user.id,
        course_id=cs.id,
        title="Submit Lab 2 report",
        deadline=now + timedelta(days=5),
        priority="medium",
    )
    done_task = Task(
        user_id=user.id,
        course_id=cs.id,
        title="Review Lab 1 feedback",
        priority="low",
        status="completed",
        completed=True,
        completed_at=now - timedelta(days=2),
    )
    db.session.add_all([project_task, reading_task, math_task, lab_task, done_task])
    db.session.flush()

    db.session.add_all(
        [
            Subtask(
                task_id=project_task.id,
                title="Draft the system flowchart",
                completed=True,
                completed_at=now - timedelta(days=2),
                position=0,
            ),
            Subtask(
                task_id=project_task.id,
                title="Write the authentication diagram",
                completed=True,
                completed_at=now - timedelta(days=1),
                position=1,
            ),
            Subtask(
                task_id=project_task.id,
                title="Add the CRUD diagram",
                position=2,
            ),
        ]
    )

    # Five consecutive study days, which produces a five-day streak.
    for offset in range(5):
        day = today - timedelta(days=offset)
        started = datetime.combine(day, time(19, 0))
        db.session.add(
            StudySession(
                user_id=user.id,
                course_id=dsa.id if offset % 2 == 0 else cs.id,
                duration_minutes=75,
                started_at=started,
                completed_at=started + timedelta(minutes=75),
                source="timer",
            )
        )

    for front, back in (
        ("What is a stack?", "A last-in, first-out structure: push and pop at one end."),
        ("What is a queue?", "A first-in, first-out structure: enqueue at the back."),
        ("What does a hash table give you?", "Average O(1) lookup, insertion and deletion."),
        ("When is a set useful?", "When you only need membership tests and uniqueness."),
    ):
        db.session.add(Flashcard(course_id=dsa.id, front=front, back=back))

    quiz = Quiz(course_id=dsa.id, title="Data structures check")
    db.session.add(quiz)
    db.session.flush()
    db.session.add_all(
        [
            QuizQuestion(
                quiz_id=quiz.id,
                position=0,
                prompt="Which structure is LIFO?",
                options=["Queue", "Stack", "Graph", "Tree"],
                correct_index=1,
            ),
            QuizQuestion(
                quiz_id=quiz.id,
                position=1,
                prompt="What is the average lookup time in a hash table?",
                options=["O(1)", "O(log n)", "O(n)", "O(n^2)"],
                correct_index=0,
            ),
            QuizAttempt(
                quiz_id=quiz.id,
                user_id=user.id,
                score=1,
                total=2,
                answers=[1, 2],
                completed_at=now - timedelta(days=1),
            ),
        ]
    )

    db.session.add_all(
        [
            Note(
                user_id=user.id,
                course_id=dsa.id,
                title="Big-O cheat sheet",
                folder="DSA",
                pinned=True,
                content=(
                    "<h2>Common growth rates</h2><ul>"
                    "<li><strong>O(1)</strong> constant</li>"
                    "<li><strong>O(log n)</strong> binary search</li>"
                    "<li><strong>O(n)</strong> linear scan</li>"
                    "<li><strong>O(n log n)</strong> sorting</li>"
                    "</ul>"
                ),
            ),
            Note(
                user_id=user.id,
                course_id=math.id,
                title="Counting principles",
                content="<p>Product rule, sum rule and the pigeonhole principle.</p>",
            ),
            Note(
                user_id=user.id,
                course_id=ge.id,
                title="Report outline",
                content="<p>Introduction, method, results, conclusion.</p>",
            ),
        ]
    )

    db.session.add_all(
        [
            Task(
                user_id=user.id,
                course_id=dsa.id,
                title="DSA final project",
                kind="project",
                deadline=now + timedelta(days=9),
                priority="high",
                status="in_progress",
            ),
            Task(
                user_id=user.id,
                course_id=cs.id,
                title="Lab 2 report",
                kind="assignment",
                deadline=now + timedelta(days=5),
                priority="medium",
                status="not_started",
            ),
            Task(
                user_id=user.id,
                course_id=math.id,
                title="Quiz 1",
                kind="quiz",
                deadline=now - timedelta(days=2),
                priority="medium",
                status="completed",
                completed=True,
                completed_at=now - timedelta(days=2),
            ),
        ]
    )

    db.session.add(
        StudyGoal(
            user_id=user.id,
            goal_date=today,
            kind="study_minutes",
            target=60,
        )
    )

    event_start = datetime.combine(today + timedelta(days=1), time(18, 0))
    db.session.add(
        CalendarEvent(
            user_id=user.id,
            course_id=dsa.id,
            title="Group study session",
            description="Review stacks, queues and hash tables.",
            category="study",
            start_at=event_start,
            end_at=event_start + timedelta(hours=2),
        )
    )


def _summary(user: User) -> str:
    return (
        f"  courses:        {Course.query.filter_by(user_id=user.id).count()}\n"
        f"  tasks:          {Task.query.filter_by(user_id=user.id).count()}\n"
        f"  class meetings: {ClassSchedule.query.filter_by(user_id=user.id).count()}\n"
        f"  study sessions: {StudySession.query.filter_by(user_id=user.id).count()}\n"
        f"  flashcards:     {Flashcard.query.join(Course).filter(Course.user_id == user.id).count()}\n"
        f"  notes:          {Note.query.filter_by(user_id=user.id).count()}\n"
        f"  requirements:   {Task.query.filter(Task.user_id == user.id, Task.kind != 'task').count()}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Create sample data for Index.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="delete and rebuild the demo account's records",
    )
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        user = User.query.filter_by(email=DEMO_EMAIL).first()

        if user is not None and not args.reset:
            print(f"Demo data already exists for {DEMO_EMAIL}.")
            print("Run  python seed.py --reset  to rebuild it.")
            return

        if user is None:
            user = User(full_name=DEMO_NAME, email=DEMO_EMAIL)
            user.set_password(DEMO_PASSWORD)
            db.session.add(user)
            db.session.flush()
        else:
            _clear_demo(user)

        _populate(user)
        db.session.commit()

        print("Sample data ready.")
        print(f"  login:    {DEMO_EMAIL}")
        print(f"  password: {DEMO_PASSWORD}")
        print(_summary(user))


if __name__ == "__main__":
    main()
