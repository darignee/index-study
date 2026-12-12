import random
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import (
    Course,
    PracticeExam,
    PracticeExamAttempt,
    PracticeExamQuestion,
    Quiz,
)

practice_bp = Blueprint("practice", __name__, url_prefix="/practice")

ORDERS = {"sequential", "random"}


def owned_exam(exam_id: int) -> PracticeExam:
    exam = db.session.get(PracticeExam, exam_id)
    if (
        exam is None
        or exam.user_id != current_user.id
        or exam.deleted_at is not None
    ):
        abort(404)
    return exam


def owned_attempt(attempt_id: int) -> PracticeExamAttempt:
    attempt = db.session.get(PracticeExamAttempt, attempt_id)
    if attempt is None or attempt.user_id != current_user.id:
        abort(404)
    if attempt.exam.deleted_at is not None or attempt.exam.user_id != current_user.id:
        abort(404)
    return attempt


def active_courses():
    return (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )


def active_quizzes(course_id=None):
    query = (
        Quiz.query.join(Course)
        .filter(
            Course.user_id == current_user.id,
            Course.deleted_at.is_(None),
            Quiz.deleted_at.is_(None),
        )
    )
    if course_id:
        query = query.filter(Quiz.course_id == course_id)
    return query.order_by(Quiz.title).all()


def _last_attempt(exam):
    return (
        PracticeExamAttempt.query.filter_by(exam_id=exam.id, user_id=current_user.id)
        .order_by(PracticeExamAttempt.completed_at.desc())
        .first()
    )


def _best_attempt(exam):
    attempts = PracticeExamAttempt.query.filter_by(
        exam_id=exam.id, user_id=current_user.id
    ).all()
    if not attempts:
        return None
    return max(
        attempts,
        key=lambda attempt: (
            attempt.score / attempt.total if attempt.total else 0,
            attempt.completed_at,
        ),
    )


def _manual_questions(form):
    prompts = form.getlist("manual_prompt")
    options_a = form.getlist("manual_option_a")
    options_b = form.getlist("manual_option_b")
    options_c = form.getlist("manual_option_c")
    options_d = form.getlist("manual_option_d")
    corrects = form.getlist("manual_correct")
    explanations = form.getlist("manual_explanation")

    questions = []
    for index, prompt in enumerate(prompts):
        if not prompt.strip():
            continue
        options = [
            options_a[index] if index < len(options_a) else "",
            options_b[index] if index < len(options_b) else "",
            options_c[index] if index < len(options_c) else "",
            options_d[index] if index < len(options_d) else "",
        ]
        options = [option.strip() for option in options]
        if any(not option for option in options):
            continue
        try:
            correct = int(corrects[index])
        except (IndexError, ValueError):
            correct = 0
        if correct not in range(4):
            correct = 0
        questions.append(
            {
                "prompt": prompt.strip()[:4000],
                "options": [option[:1000] for option in options],
                "correct": correct,
                "explanation": (
                    explanations[index].strip()[:4000]
                    if index < len(explanations)
                    else ""
                ),
                "source_quiz_id": None,
                "source_question_id": None,
            }
        )
    return questions


@practice_bp.route("/")
@login_required
def index():
    exams = (
        PracticeExam.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(PracticeExam.created_at.desc())
        .all()
    )
    rows = []
    for exam in exams:
        rows.append(
            {
                "exam": exam,
                "last": _last_attempt(exam),
                "best": _best_attempt(exam),
                "questions": len(exam.questions),
                "attempts": len(exam.attempts),
            }
        )

    attempts = (
        PracticeExamAttempt.query.join(PracticeExam)
        .filter(
            PracticeExamAttempt.user_id == current_user.id,
            PracticeExam.deleted_at.is_(None),
        )
        .order_by(PracticeExamAttempt.completed_at.desc())
        .limit(15)
        .all()
    )

    return render_template(
        "sections/practice.html",
        rows=rows,
        attempts=attempts,
        courses=active_courses(),
    )


@practice_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    courses = active_courses()
    course_id = request.values.get("course_id", type=int)
    quizzes = active_quizzes(course_id)

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Give this practice exam a title.", "danger")
            return redirect(url_for("practice.create", course_id=course_id or ""))

        course = None
        if course_id:
            course = db.session.get(Course, course_id)
            if (
                course is None
                or course.user_id != current_user.id
                or course.deleted_at is not None
            ):
                flash("That course is not available.", "danger")
                return redirect(url_for("practice.create"))

        selected_ids = {
            value for value in request.form.getlist("quiz_ids") if value.isdigit()
        }
        pool = []
        for quiz in active_quizzes(course.id if course else None):
            if selected_ids and str(quiz.id) not in selected_ids:
                continue
            for question in quiz.questions:
                pool.append(
                    {
                        "prompt": question.prompt,
                        "options": list(question.options),
                        "correct": question.correct_index,
                        "explanation": "",
                        "source_quiz_id": quiz.id,
                        "source_question_id": question.id,
                    }
                )

        pool.extend(_manual_questions(request.form))

        if not pool:
            flash(
                "Choose at least one quiz with questions or add a manual question.",
                "danger",
            )
            return redirect(url_for("practice.create", course_id=course_id or ""))

        order = request.form.get("question_order", "sequential")
        if order not in ORDERS:
            order = "sequential"
        if order == "random":
            random.shuffle(pool)

        try:
            count = int(request.form.get("question_count", 0))
        except (TypeError, ValueError):
            count = 0
        if count > 0:
            pool = pool[:count]

        try:
            time_limit = int(request.form.get("time_limit_minutes", 0))
        except (TypeError, ValueError):
            time_limit = 0
        if time_limit <= 0:
            time_limit = None

        try:
            passing = int(request.form.get("passing_percent", 0))
        except (TypeError, ValueError):
            passing = 0
        if passing <= 0 or passing > 100:
            passing = None

        exam = PracticeExam(
            user_id=current_user.id,
            course_id=course.id if course else None,
            title=title[:160],
            time_limit_minutes=time_limit,
            passing_percent=passing,
            question_order=order,
        )
        db.session.add(exam)
        db.session.flush()

        for position, question in enumerate(pool):
            db.session.add(
                PracticeExamQuestion(
                    exam_id=exam.id,
                    position=position,
                    prompt=question["prompt"],
                    options=question["options"],
                    correct_index=question["correct"],
                    explanation=question["explanation"] or None,
                    source_quiz_id=question["source_quiz_id"],
                    source_question_id=question["source_question_id"],
                )
            )

        db.session.commit()
        flash(
            f"Practice exam created with {len(pool)} question"
            f"{'' if len(pool) == 1 else 's'}. Original quizzes were not changed.",
            "success",
        )
        return redirect(url_for("practice.detail", exam_id=exam.id))

    return render_template(
        "sections/practice_form.html",
        courses=courses,
        quizzes=quizzes,
        selected_course_id=course_id,
    )


@practice_bp.route("/<int:exam_id>")
@login_required
def detail(exam_id):
    exam = owned_exam(exam_id)
    attempts = (
        PracticeExamAttempt.query.filter_by(exam_id=exam.id, user_id=current_user.id)
        .order_by(PracticeExamAttempt.completed_at.desc())
        .all()
    )
    best = _best_attempt(exam)
    return render_template(
        "sections/practice_detail.html", exam=exam, attempts=attempts, best=best
    )


@practice_bp.route("/<int:exam_id>/take")
@login_required
def take(exam_id):
    exam = owned_exam(exam_id)
    if not exam.questions:
        flash("This practice exam has no questions.", "warning")
        return redirect(url_for("practice.detail", exam_id=exam.id))
    return render_template("sections/practice_take.html", exam=exam)


@practice_bp.route("/<int:exam_id>/submit", methods=["POST"])
@login_required
def submit(exam_id):
    exam = owned_exam(exam_id)

    answers = {}
    score = 0
    for question in exam.questions:
        raw = request.form.get(f"q_{question.id}", "")
        try:
            chosen = int(raw)
        except (TypeError, ValueError):
            chosen = None
        if chosen is not None and 0 <= chosen < len(question.options):
            answers[str(question.id)] = chosen
            if chosen == question.correct_index:
                score += 1

    try:
        duration = int(request.form.get("duration_seconds", 0))
    except (TypeError, ValueError):
        duration = 0
    duration = max(0, min(duration, 24 * 3600))

    completed = datetime.utcnow()
    attempt = PracticeExamAttempt(
        exam_id=exam.id,
        user_id=current_user.id,
        score=score,
        total=len(exam.questions),
        answers=answers,
        started_at=completed - timedelta(seconds=duration) if duration else None,
        completed_at=completed,
        duration_seconds=duration or None,
    )
    db.session.add(attempt)
    db.session.commit()
    return redirect(url_for("practice.result", attempt_id=attempt.id))


@practice_bp.route("/attempts/<int:attempt_id>")
@login_required
def result(attempt_id):
    attempt = owned_attempt(attempt_id)
    rows = []
    for question in attempt.exam.questions:
        chosen = (attempt.answers or {}).get(str(question.id))
        rows.append(
            {
                "question": question,
                "chosen": chosen,
                "correct": chosen == question.correct_index,
            }
        )
    percent = (
        round(attempt.score / attempt.total * 100, 1) if attempt.total else 0
    )
    passed = None
    if attempt.exam.passing_percent is not None:
        passed = percent >= attempt.exam.passing_percent
    return render_template(
        "sections/practice_result.html",
        attempt=attempt,
        rows=rows,
        percent=percent,
        passed=passed,
    )


@practice_bp.route("/<int:exam_id>/delete", methods=["POST"])
@login_required
def delete(exam_id):
    exam = owned_exam(exam_id)
    exam.deleted_at = datetime.utcnow()
    db.session.commit()
    flash("Practice exam removed. Its saved attempts were kept.", "info")
    return redirect(url_for("practice.index"))
