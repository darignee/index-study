from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Course, Flashcard, Quiz, QuizAttempt, QuizQuestion

quizzes_bp = Blueprint("quizzes", __name__, url_prefix="/quizzes")


def owned_course(course_id: int) -> Course:
    course = db.session.get(Course, course_id)
    if course is None or course.user_id != current_user.id or course.deleted_at is not None:
        abort(404)
    return course


def owned_quiz(quiz_id: int) -> Quiz:
    quiz = db.session.get(Quiz, quiz_id)
    if (
        quiz is None
        or quiz.course.user_id != current_user.id
        or quiz.deleted_at is not None
        or quiz.course.deleted_at is not None
    ):
        abort(404)
    return quiz


def owned_card(card_id: int) -> Flashcard:
    card = db.session.get(Flashcard, card_id)
    if (
        card is None
        or card.course.user_id != current_user.id
        or card.deleted_at is not None
        or card.course.deleted_at is not None
    ):
        abort(404)
    return card


def _duration_seconds() -> int | None:
    """Elapsed time reported by the quiz page stopwatch."""
    try:
        seconds = int(request.form.get("duration_seconds", ""))
    except (TypeError, ValueError):
        return None
    return max(0, min(seconds, 24 * 3600))


@quizzes_bp.route("/")
@login_required
def index():
    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )

    course_data = []
    for course in courses:
        quizzes = []
        for quiz in sorted(
            [q for q in course.quizzes if q.deleted_at is None],
            key=lambda q: q.created_at,
            reverse=True,
        ):
            latest = (
                QuizAttempt.query.filter_by(quiz_id=quiz.id, user_id=current_user.id)
                .order_by(QuizAttempt.completed_at.desc())
                .first()
            )
            quizzes.append({"quiz": quiz, "latest": latest, "questions": len(quiz.questions)})
        course_data.append(
            {
                "course": course,
                "cards": len([card for card in course.flashcards if card.deleted_at is None]),
                "quizzes": quizzes,
            }
        )

    attempts = (
        QuizAttempt.query.join(Quiz)
        .filter(
            QuizAttempt.user_id == current_user.id,
            Quiz.deleted_at.is_(None),
            Quiz.course.has(Course.deleted_at.is_(None)),
        )
        .order_by(QuizAttempt.completed_at.desc())
        .limit(10)
        .all()
    )

    return render_template(
        "sections/quizzes.html", course_data=course_data, attempts=attempts
    )


# ---------- Flashcards ----------


@quizzes_bp.route("/flashcards")
@login_required
def flashcards():
    course_id = request.args.get("course_id", type=int)
    course = owned_course(course_id) if course_id else None

    query = (
        Flashcard.query.join(Course)
        .filter(
            Course.user_id == current_user.id,
            Course.deleted_at.is_(None),
            Flashcard.deleted_at.is_(None),
        )
    )
    if course:
        query = query.filter(Flashcard.course_id == course.id)
    cards = query.order_by(Flashcard.created_at.asc()).all()

    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )
    return render_template(
        "sections/flashcards_study.html",
        cards=cards,
        course=course,
        courses=courses,
    )


@quizzes_bp.route("/flashcards/new", methods=["POST"])
@login_required
def create_card():
    course = owned_course(request.form.get("course_id", type=int))
    front = request.form.get("front", "").strip()
    back = request.form.get("back", "").strip()

    if not front or not back:
        flash("A flashcard needs both a question and an answer.", "danger")
        return redirect(url_for("quizzes.flashcards", course_id=course.id))

    db.session.add(Flashcard(course_id=course.id, front=front[:4000], back=back[:4000]))
    db.session.commit()
    flash("Flashcard added.", "success")
    return redirect(url_for("quizzes.flashcards", course_id=course.id))


@quizzes_bp.route("/flashcards/<int:card_id>/edit", methods=["POST"])
@login_required
def edit_card(card_id):
    card = owned_card(card_id)
    front = request.form.get("front", "").strip()
    back = request.form.get("back", "").strip()
    if not front or not back:
        flash("A flashcard needs both a question and an answer.", "danger")
    else:
        card.front = front[:4000]
        card.back = back[:4000]
        db.session.commit()
        flash("Flashcard updated.", "success")
    return redirect(url_for("quizzes.flashcards", course_id=card.course_id))


@quizzes_bp.route("/flashcards/<int:card_id>/delete", methods=["POST"])
@login_required
def delete_card(card_id):
    card = owned_card(card_id)
    course_id = card.course_id
    card.deleted_at = datetime.utcnow()
    db.session.commit()
    flash("Flashcard moved to Recently Deleted.", "info")
    return redirect(url_for("quizzes.flashcards", course_id=course_id))


@quizzes_bp.route("/flashcards/<int:card_id>/review", methods=["POST"])
@login_required
def review_card(card_id):
    """Record a flashcard review for daily goal tracking."""
    card = owned_card(card_id)
    from ..models import FlashcardReview

    db.session.add(
        FlashcardReview(user_id=current_user.id, flashcard_id=card.id)
    )
    db.session.commit()
    return {"ok": True, "card_id": card.id}



# ---------- Quizzes ----------


@quizzes_bp.route("/new", methods=["GET", "POST"])
@login_required
def create_quiz():
    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )

    if request.method == "POST":
        course = owned_course(request.form.get("course_id", type=int))
        title = request.form.get("title", "").strip()
        prompts = request.form.getlist("q_prompt")
        option_a = request.form.getlist("q_option_a")
        option_b = request.form.getlist("q_option_b")
        option_c = request.form.getlist("q_option_c")
        option_d = request.form.getlist("q_option_d")
        corrects = request.form.getlist("q_correct")

        if not title:
            flash("Give the quiz a title.", "danger")
        else:
            questions = []
            for index, prompt in enumerate(prompts):
                options = [
                    option_a[index] if index < len(option_a) else "",
                    option_b[index] if index < len(option_b) else "",
                    option_c[index] if index < len(option_c) else "",
                    option_d[index] if index < len(option_d) else "",
                ]
                options = [option.strip() for option in options]
                if not prompt.strip() or any(not option for option in options):
                    continue
                try:
                    correct = int(corrects[index])
                except (IndexError, ValueError):
                    correct = 0
                questions.append(
                    {
                        "prompt": prompt.strip()[:2000],
                        "options": [option[:500] for option in options],
                        "correct": correct if 0 <= correct <= 3 else 0,
                        "position": len(questions),
                    }
                )

            if not questions:
                flash("Add at least one complete question with four options.", "danger")
            else:
                quiz = Quiz(course_id=course.id, title=title[:160])
                db.session.add(quiz)
                db.session.flush()
                for question in questions:
                    db.session.add(
                        QuizQuestion(
                            quiz_id=quiz.id,
                            position=question["position"],
                            prompt=question["prompt"],
                            options=question["options"],
                            correct_index=question["correct"],
                        )
                    )
                db.session.commit()
                flash("Quiz created.", "success")
                return redirect(url_for("quizzes.index"))

    return render_template("sections/quiz_form.html", courses=courses)


@quizzes_bp.route("/<int:quiz_id>")
@login_required
def take(quiz_id):
    quiz = owned_quiz(quiz_id)
    return render_template("sections/quiz_take.html", quiz=quiz)


@quizzes_bp.route("/<int:quiz_id>/submit", methods=["POST"])
@login_required
def submit(quiz_id):
    quiz = owned_quiz(quiz_id)

    answers = {}
    score = 0
    for question in quiz.questions:
        raw = request.form.get(f"q_{question.id}", "")
        try:
            chosen = int(raw)
        except (TypeError, ValueError):
            chosen = None
        if chosen is not None and 0 <= chosen < len(question.options):
            answers[str(question.id)] = chosen
            if chosen == question.correct_index:
                score += 1

    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_id=current_user.id,
        score=score,
        total=len(quiz.questions),
        answers=answers,
        duration_seconds=_duration_seconds(),
        completed_at=datetime.utcnow(),
    )
    db.session.add(attempt)
    db.session.commit()
    return redirect(url_for("quizzes.result", attempt_id=attempt.id))


@quizzes_bp.route("/<int:quiz_id>/delete", methods=["POST"])
@login_required
def delete_quiz(quiz_id):
    quiz = owned_quiz(quiz_id)
    quiz.deleted_at = datetime.utcnow()
    db.session.commit()
    flash("Quiz moved to Recently Deleted. Its results were kept.", "info")
    return redirect(url_for("quizzes.index"))


# ---------- History ----------


@quizzes_bp.route("/attempts")
@login_required
def attempts():
    rows = (
        QuizAttempt.query.join(Quiz)
        .filter(
            QuizAttempt.user_id == current_user.id,
            Quiz.deleted_at.is_(None),
            Quiz.course.has(Course.deleted_at.is_(None)),
        )
        .order_by(QuizAttempt.completed_at.desc())
        .all()
    )
    return render_template("sections/quiz_history.html", attempts=rows)


def owned_attempt(attempt_id: int) -> QuizAttempt:
    attempt = db.session.get(QuizAttempt, attempt_id)
    if (
        attempt is None
        or attempt.user_id != current_user.id
        or attempt.quiz.deleted_at is not None
        or attempt.quiz.course.deleted_at is not None
    ):
        abort(404)
    return attempt


@quizzes_bp.route("/attempts/<int:attempt_id>")
@login_required
def result(attempt_id):
    attempt = owned_attempt(attempt_id)
    rows = []
    for question in attempt.quiz.questions:
        chosen = (attempt.answers or {}).get(str(question.id))
        rows.append(
            {
                "question": question,
                "chosen": chosen,
                "correct": chosen == question.correct_index,
            }
        )
    return render_template(
        "sections/quiz_result.html", attempt=attempt, rows=rows
    )
