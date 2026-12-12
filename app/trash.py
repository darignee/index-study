"""Restore and permanent-deletion helpers for Recently Deleted."""

from flask_login import current_user

from .extensions import db
from .models import (
    Assessment,
    CalendarEvent,
    ClassSchedule,
    Course,
    CourseResource,
    Flashcard,
    Note,
    PracticeExam,
    Quiz,
    StudyGoal,
    StudySession,
    Task,
)
from .uploads import delete_upload

TRASH_KINDS = {
    "task", "course", "meeting", "card", "quiz", "resource", "note", "assessment"
}


def _resource_for(user_id: int, resource_id: int, include_deleted: bool = False):
    resource = db.session.get(CourseResource, resource_id)
    if resource is None or resource.course.user_id != user_id:
        return None
    if not include_deleted and (
        resource.deleted_at is None or resource.course.deleted_at is not None
    ):
        return None
    return resource


def _meeting_for(user_id: int, entry_id: int, include_deleted: bool = False):
    entry = db.session.get(ClassSchedule, entry_id)
    if entry is None or entry.user_id != user_id:
        return None
    if not include_deleted and (
        entry.deleted_at is None or entry.course.deleted_at is not None
    ):
        return None
    return entry


def _card_for(user_id: int, card_id: int, include_deleted: bool = False):
    card = db.session.get(Flashcard, card_id)
    if card is None or card.course.user_id != user_id:
        return None
    if not include_deleted and (
        card.deleted_at is None or card.course.deleted_at is not None
    ):
        return None
    return card


def _quiz_for(user_id: int, quiz_id: int, include_deleted: bool = False):
    quiz = db.session.get(Quiz, quiz_id)
    if quiz is None or quiz.course.user_id != user_id:
        return None
    if not include_deleted and (
        quiz.deleted_at is None or quiz.course.deleted_at is not None
    ):
        return None
    return quiz


def _task_for(user_id: int, task_id: int, include_deleted: bool = False):
    task = db.session.get(Task, task_id)
    if task is None or task.user_id != user_id:
        return None
    if not include_deleted and task.deleted_at is None:
        return None
    return task


def _note_for(user_id: int, note_id: int, include_deleted: bool = False):
    note = db.session.get(Note, note_id)
    if note is None or note.user_id != user_id:
        return None
    if not include_deleted and note.deleted_at is None:
        return None
    return note


def _assessment_for(user_id: int, assessment_id: int, include_deleted: bool = False):
    assessment = db.session.get(Assessment, assessment_id)
    if assessment is None or assessment.user_id != user_id:
        return None
    if not include_deleted and assessment.deleted_at is None:
        return None
    return assessment


def _course_for(user_id: int, course_id: int, include_deleted: bool = False):
    course = db.session.get(Course, course_id)
    if course is None or course.user_id != user_id:
        return None
    if not include_deleted and course.deleted_at is None:
        return None
    return course


FINDERS = {
    "task": _task_for,
    "course": _course_for,
    "meeting": _meeting_for,
    "card": _card_for,
    "quiz": _quiz_for,
    "resource": _resource_for,
    "note": _note_for,
    "assessment": _assessment_for,
}


def find_item(user_id: int, kind: str, item_id: int, include_deleted: bool = False):
    finder = FINDERS.get(kind)
    if finder is None:
        return None
    return finder(user_id, item_id, include_deleted=include_deleted)


def restore_item(user_id: int, kind: str, item_id: int) -> tuple[bool, str]:
    item = find_item(user_id, kind, item_id)
    if item is None:
        return False, "That item is not in Recently Deleted."

    if kind in {"meeting", "card", "quiz", "resource"}:
        if item.course.deleted_at is not None:
            return False, "Restore the course first, then restore this item."

    item.deleted_at = None
    db.session.commit()
    return True, "Item restored."


def purge_item(user_id: int, kind: str, item_id: int) -> tuple[bool, str]:
    item = find_item(user_id, kind, item_id)
    if item is None:
        return False, "That item is not in Recently Deleted."

    if kind == "course":
        for resource in item.resources:
            delete_upload(item.id, resource.stored_name)
        # Keep the student's own records, but detach them from the course that
        # is being permanently removed so no foreign key points at a missing row.
        Task.query.filter_by(course_id=item.id).update({"course_id": None})
        StudySession.query.filter_by(course_id=item.id).update({"course_id": None})
        Note.query.filter_by(course_id=item.id).update({"course_id": None})
        Assessment.query.filter_by(course_id=item.id).update({"course_id": None})
        CalendarEvent.query.filter_by(course_id=item.id).update({"course_id": None})
        PracticeExam.query.filter_by(course_id=item.id).update({"course_id": None})
        db.session.delete(item)
    elif kind == "resource":
        delete_upload(item.course_id, item.stored_name)
        db.session.delete(item)
    elif kind == "assessment":
        StudyGoal.query.filter_by(assessment_id=item.id).update({"assessment_id": None})
        db.session.delete(item)
    else:
        db.session.delete(item)

    db.session.commit()
    return True, "Item permanently deleted."


def purge_all(user_id: int) -> int:
    """Permanently delete every item currently in the student's trash."""
    from .services import trash_items

    count = 0
    for entry in list(trash_items(user_id)):
        ok, _ = purge_item(user_id, entry["kind"], entry["id"])
        if ok:
            count += 1
    return count
