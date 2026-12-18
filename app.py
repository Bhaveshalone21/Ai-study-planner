import os
import json
from datetime import date, datetime, timedelta, timezone
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file
from flask_sqlalchemy import SQLAlchemy

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)

# Real PostgreSQL via Render DATABASE_URL; falls back to local SQLite for offline testing
raw_db_url = os.getenv("DATABASE_URL", "").strip()
is_postgres = raw_db_url.startswith("postgres://") or raw_db_url.startswith("postgresql://")
if raw_db_url:
    if raw_db_url.startswith("postgres://"):
        raw_db_url = raw_db_url.replace("postgres://", "postgresql://", 1)
    db_uri = raw_db_url
else:
    db_uri = f"sqlite:///{os.path.join(BASE_DIR, 'study_planner.db')}"

DB_ENGINE_LABEL = "PostgreSQL" if is_postgres else "SQLite (Local)"

app.config["SQLALCHEMY_DATABASE_URI"] = db_uri
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}

db = SQLAlchemy(app)

IST = timezone(timedelta(hours=5, minutes=30))


def today_ist() -> date:
    return datetime.now(IST).date()


def now_ist() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


# ---------------------------------------------------------
# Database Models (SQLAlchemy ORM — PostgreSQL & SQLite)
# ---------------------------------------------------------
class Settings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_name = db.Column(db.String(80), nullable=False, default="Bhavesh")
    daily_hours = db.Column(db.Float, nullable=False, default=4.0)
    start_time = db.Column(db.String(10), nullable=False, default="09:00")

    def to_dict(self):
        return {
            "student_name": self.student_name,
            "daily_hours": round(self.daily_hours, 2),
            "start_time": self.start_time,
        }


class Topic(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(80), nullable=False)
    name = db.Column(db.String(140), nullable=False)
    difficulty = db.Column(db.Integer, nullable=False, default=3)  # 1 (Easy) - 5 (Hard)
    status = db.Column(db.String(20), nullable=False, default="pending")
    mastery_score = db.Column(db.Integer, nullable=False, default=0)  # 0 - 100
    ease_factor = db.Column(db.Float, nullable=False, default=2.5)  # SM-2 EF
    interval_days = db.Column(db.Integer, nullable=False, default=0)
    repetitions = db.Column(db.Integer, nullable=False, default=0)
    last_quality = db.Column(db.Integer, nullable=True)  # 1 - 5
    next_review_date = db.Column(db.Date, nullable=False, default=today_ist)
    total_minutes_studied = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=now_ist)

    def to_dict(self):
        today = today_ist()
        days_until = (self.next_review_date - today).days
        return {
            "id": self.id,
            "subject": self.subject,
            "name": self.name,
            "difficulty": self.difficulty,
            "status": self.status,
            "mastery_score": self.mastery_score,
            "ease_factor": round(self.ease_factor, 2),
            "interval_days": self.interval_days,
            "repetitions": self.repetitions,
            "last_quality": self.last_quality,
            "next_review_date": self.next_review_date.isoformat(),
            "days_until_review": days_until,
            "is_due": days_until <= 0,
            "total_minutes_studied": self.total_minutes_studied,
        }


class StudyLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey("topic.id"), nullable=True)
    subject = db.Column(db.String(80), nullable=False)
    topic_name = db.Column(db.String(140), nullable=False)
    minutes_studied = db.Column(db.Integer, nullable=False)
    quality_rating = db.Column(db.Integer, nullable=False)
    interval_after = db.Column(db.Integer, nullable=False)
    studied_date = db.Column(db.Date, nullable=False, default=today_ist)
    created_at = db.Column(db.DateTime, nullable=False, default=now_ist)

    def to_dict(self):
        return {
            "id": self.id,
            "topic_id": self.topic_id,
            "subject": self.subject,
            "topic_name": self.topic_name,
            "minutes_studied": self.minutes_studied,
            "quality_rating": self.quality_rating,
            "interval_after": self.interval_after,
            "studied_date": self.studied_date.isoformat(),
        }


# ---------------------------------------------------------
# Demo Seed Data (CSE Student Context)
# ---------------------------------------------------------
def get_or_create_settings() -> Settings:
    settings = Settings.query.first()
    if not settings:
        settings = Settings(student_name="Bhavesh", daily_hours=4.0, start_time="09:00")
        db.session.add(settings)
        db.session.commit()
    return settings


def seed_demo_data(force: bool = False):
    if force:
        StudyLog.query.delete()
        Topic.query.delete()
        Settings.query.delete()
        db.session.commit()

    get_or_create_settings()
    if Topic.query.count() > 0:
        return

    today = today_ist()
    sample_topics = [
        dict(subject="DSA", name="Dynamic Programming (Knapsack & LCS)", difficulty=5, status="weak", mastery_score=38, ease_factor=2.1, interval_days=1, repetitions=0, last_quality=2, next_review_date=today - timedelta(days=2), total_minutes_studied=95),
        dict(subject="Operating Systems", name="Deadlocks & Banker's Algorithm", difficulty=4, status="weak", mastery_score=44, ease_factor=2.2, interval_days=1, repetitions=0, last_quality=2, next_review_date=today - timedelta(days=1), total_minutes_studied=60),
        dict(subject="DBMS", name="Normalization (1NF to BCNF)", difficulty=4, status="learning", mastery_score=62, ease_factor=2.4, interval_days=2, repetitions=1, last_quality=3, next_review_date=today, total_minutes_studied=75),
        dict(subject="Computer Networks", name="TCP Congestion Control & Flow", difficulty=4, status="pending", mastery_score=0, ease_factor=2.5, interval_days=0, repetitions=0, last_quality=None, next_review_date=today, total_minutes_studied=0),
        dict(subject="Java OOP", name="Multithreading & Synchronization", difficulty=3, status="pending", mastery_score=0, ease_factor=2.5, interval_days=0, repetitions=0, last_quality=None, next_review_date=today, total_minutes_studied=0),
        dict(subject="DSA", name="Graphs (BFS, DFS & Dijkstra)", difficulty=5, status="on_track", mastery_score=74, ease_factor=2.5, interval_days=5, repetitions=2, last_quality=4, next_review_date=today, total_minutes_studied=130),
        dict(subject="DBMS", name="SQL Joins & Indexing", difficulty=3, status="mastered", mastery_score=89, ease_factor=2.7, interval_days=7, repetitions=3, last_quality=5, next_review_date=today + timedelta(days=4), total_minutes_studied=110),
        dict(subject="Java OOP", name="Collections Framework & HashMap", difficulty=2, status="mastered", mastery_score=92, ease_factor=2.8, interval_days=10, repetitions=3, last_quality=5, next_review_date=today + timedelta(days=6), total_minutes_studied=85),
    ]

    created_topics = []
    for item in sample_topics:
        t = Topic(**item)
        db.session.add(t)
        created_topics.append(t)
    db.session.flush()

    sample_logs = [
        (created_topics[6], 50, 4, 3, today - timedelta(days=6)),
        (created_topics[0], 55, 2, 1, today - timedelta(days=5)),
        (created_topics[7], 45, 5, 6, today - timedelta(days=4)),
        (created_topics[5], 65, 4, 5, today - timedelta(days=3)),
        (created_topics[1], 60, 2, 1, today - timedelta(days=2)),
        (created_topics[2], 75, 3, 2, today - timedelta(days=1)),
        (created_topics[6], 60, 5, 7, today - timedelta(days=1)),
    ]
    for t, mins, qual, interval_after, d in sample_logs:
        db.session.add(
            StudyLog(
                topic_id=t.id,
                subject=t.subject,
                topic_name=t.name,
                minutes_studied=mins,
                quality_rating=qual,
                interval_after=interval_after,
                studied_date=d,
            )
        )
    db.session.commit()


# ---------------------------------------------------------
# Algorithm 1: Modified SM-2 Spaced Repetition Formula
# ---------------------------------------------------------
def apply_sm2(topic: Topic, quality: int) -> dict:
    today = today_ist()
    old_ef = topic.ease_factor
    old_interval = topic.interval_days
    old_reps = topic.repetitions
    old_mastery = topic.mastery_score
    is_first = topic.last_quality is None

    if quality < 3:
        topic.repetitions = 0
        topic.interval_days = 1
        topic.ease_factor = round(max(1.3, old_ef - 0.2), 2)
        topic.status = "weak"
    else:
        new_reps = old_reps + 1
        if new_reps == 1:
            raw_interval = 1
        elif new_reps == 2:
            raw_interval = 6
        else:
            raw_interval = round(max(1, old_interval) * old_ef)

        difficulty_factor = 1.0 - (topic.difficulty - 3) * 0.08
        topic.interval_days = max(1, round(raw_interval * difficulty_factor))
        topic.repetitions = new_reps

        ef_delta = 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)
        topic.ease_factor = round(max(1.3, old_ef + ef_delta), 2)

        if quality == 5 and new_reps >= 2:
            topic.status = "mastered"
        elif quality >= 4:
            topic.status = "on_track"
        else:
            topic.status = "learning"

    if is_first:
        topic.mastery_score = quality * 20
    else:
        topic.mastery_score = max(5, min(100, round(0.4 * old_mastery + 0.6 * (quality * 20))))

    if topic.mastery_score < 55:
        topic.status = "weak"
    elif topic.mastery_score >= 85 and topic.repetitions >= 2 and quality >= 4:
        topic.status = "mastered"

    topic.last_quality = quality
    topic.next_review_date = today + timedelta(days=topic.interval_days)

    return {
        "old_ease_factor": round(old_ef, 2),
        "new_ease_factor": topic.ease_factor,
        "old_interval": old_interval,
        "new_interval": topic.interval_days,
        "old_mastery": old_mastery,
        "new_mastery": topic.mastery_score,
        "status": topic.status,
        "next_review_date": topic.next_review_date.isoformat(),
        "formula_note": (
            "Weak rating (<3): reps reset to 0, interval = 1 day (urgent reschedule)"
            if quality < 3
            else f"Passed ({quality}/5): SM-2 interval scaled by difficulty factor ({round(1.0 - (topic.difficulty - 3) * 0.08, 2)}x)"
        ),
    }


# ---------------------------------------------------------
# Algorithm 2: Greedy Priority Daily Schedule Generator
# ---------------------------------------------------------
def format_minutes_to_ampm(total_minutes: int) -> str:
    total_minutes = total_minutes % 1440
    h24 = total_minutes // 60
    m = total_minutes % 60
    suffix = "AM" if h24 < 12 else "PM"
    h12 = h24 % 12 or 12
    return f"{h12:02d}:{m:02d} {suffix}"


def parse_start_minutes(start_time_str: str) -> int:
    try:
        parts = start_time_str.strip().split(":")
        h = max(0, min(23, int(parts[0])))
        m = max(0, min(59, int(parts[1])))
        return h * 60 + m
    except Exception:
        return 9 * 60


def generate_daily_schedule(topics: list[Topic], daily_hours: float, start_time_str: str) -> dict:
    today = today_ist()
    budget_mins = max(30, int(round(daily_hours * 60)))

    candidates = []
    for t in topics:
        days_until = (t.next_review_date - today).days
        if days_until > 0 and t.status != "pending":
            continue

        reasons = []
        score = t.difficulty * 2.0
        if days_until < 0:
            overdue_days = min(7, abs(days_until))
            score += 8.0 + overdue_days * 1.5
            reasons.append(f"Overdue by {abs(days_until)}d")
        elif days_until == 0 and t.last_quality is not None:
            score += 6.0
            reasons.append("Due for review today")

        if t.status == "weak":
            score += 5.5
            reasons.append("Weak topic priority")
        elif t.last_quality is None:
            score += 3.0
            reasons.append("Not studied yet")

        mastery_gap = (100 - t.mastery_score) / 20.0
        score += mastery_gap
        if t.difficulty >= 4:
            reasons.append(f"High difficulty ({t.difficulty}/5)")

        base_duration_map = {5: 60, 4: 50, 3: 45, 2: 35, 1: 30}
        rec_mins = base_duration_map.get(t.difficulty, 45)
        if t.status == "weak":
            rec_mins = min(75, rec_mins + 10)

        candidates.append((round(score, 1), t, rec_mins, reasons or ["Scheduled revision"]))

    candidates.sort(key=lambda x: (-x[0], -x[1].difficulty, x[1].next_review_date))

    schedule = []
    remaining = budget_mins
    cursor = parse_start_minutes(start_time_str)
    allocated = 0

    for idx, (priority_score, t, rec_mins, reasons) in enumerate(candidates):
        if remaining < 20:
            break
        block_mins = rec_mins if rec_mins <= remaining else remaining
        start_label = format_minutes_to_ampm(cursor)
        end_label = format_minutes_to_ampm(cursor + block_mins)

        schedule.append({
            "order": idx + 1,
            "topic_id": t.id,
            "subject": t.subject,
            "topic_name": t.name,
            "difficulty": t.difficulty,
            "status": t.status,
            "mastery_score": t.mastery_score,
            "priority_score": priority_score,
            "minutes": block_mins,
            "start_time": start_label,
            "end_time": end_label,
            "reasons": reasons,
            "break_after": 10 if (remaining - block_mins >= 20) else 0,
        })

        remaining -= block_mins
        allocated += block_mins
        cursor += block_mins + (10 if remaining >= 20 else 0)

    return {
        "budget_minutes": budget_mins,
        "allocated_minutes": allocated,
        "remaining_minutes": remaining,
        "blocks": schedule,
        "candidate_count": len(candidates),
    }


# ---------------------------------------------------------
# Analytics Aggregation
# ---------------------------------------------------------
def build_analytics(topics: list[Topic]) -> dict:
    today = today_ist()
    subject_buckets: dict[str, list[int]] = {}
    status_counts = {"mastered": 0, "on_track": 0, "learning": 0, "weak": 0, "pending": 0}
    overdue_count = 0

    for t in topics:
        subject_buckets.setdefault(t.subject, []).append(t.mastery_score)
        status_counts[t.status] = status_counts.get(t.status, 0) + 1
        if t.next_review_date <= today and t.status != "mastered":
            overdue_count += 1

    subject_mastery = [
        {"subject": subj, "avg_mastery": round(sum(scores) / len(scores)), "topic_count": len(scores)}
        for subj, scores in sorted(subject_buckets.items())
    ]

    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    day_totals = {d: 0 for d in days}
    logs = StudyLog.query.filter(StudyLog.studied_date >= days[0]).all()
    for log in logs:
        if log.studied_date in day_totals:
            day_totals[log.studied_date] += log.minutes_studied

    weekly_study = [
        {"date": d.isoformat(), "label": d.strftime("%d %b"), "minutes": day_totals[d]}
        for d in days
    ]

    avg_mastery = round(sum(t.mastery_score for t in topics) / len(topics)) if topics else 0
    weak_count = status_counts.get("weak", 0)

    return {
        "total_topics": len(topics),
        "avg_mastery": avg_mastery,
        "weak_count": weak_count,
        "overdue_count": overdue_count,
        "mastered_count": status_counts.get("mastered", 0),
        "weekly_total_minutes": sum(day_totals.values()),
        "subject_mastery": subject_mastery,
        "status_counts": status_counts,
        "weekly_study": weekly_study,
    }


# ---------------------------------------------------------
# AI Progress Feedback (Gemini 3.5 Flash-Lite + Fallback)
# ---------------------------------------------------------
def build_rule_based_feedback(settings: Settings, analytics: dict, weak_topics: list[Topic], schedule: dict) -> dict:
    total = analytics["total_topics"]
    avg = analytics["avg_mastery"]
    weak_names = [f"{t.subject}: {t.name} ({t.mastery_score}%)" for t in weak_topics[:3]]

    if total == 0:
        return {
            "engine": "Rule-Based Coach",
            "summary": "No topics have been added yet. Add your subjects and difficulty ratings to generate a personalized study plan.",
            "weak_focus": "Start by adding at least 3-4 topics ranging from difficulty 2 to 5.",
            "next_steps": [
                "Set your realistic daily study hours above.",
                "Add weak or high-difficulty topics first so the greedy scheduler prioritizes them.",
                "Rate each completed session (2-5) to activate SM-2 spaced repetition.",
            ],
            "motivation": "Small consistent sessions beat last-minute cramming every time.",
        }

    weak_line = (
        f"Prioritize urgent spaced-repetition reviews for {', '.join(weak_names)}."
        if weak_names
        else "No topics are flagged as weak right now—keep following your scheduled SM-2 intervals to retain mastery."
    )

    lowest_subj = min(analytics["subject_mastery"], key=lambda x: x["avg_mastery"]) if analytics["subject_mastery"] else None
    next_steps = []
    if schedule["blocks"]:
        first = schedule["blocks"][0]
        next_steps.append(f"Start today's {first['start_time']} block with {first['subject']} — {first['topic_name']} ({first['minutes']} min).")
    if lowest_subj:
        next_steps.append(f"Focus extra active recall practice on {lowest_subj['subject']} (lowest average mastery: {lowest_subj['avg_mastery']}%).")
    next_steps.append(f"Keep daily commitment near {settings.daily_hours} hrs and log honest recall scores after every session.")

    if avg >= 75:
        summary = f"Strong momentum! Your average mastery is {avg}% across {total} topics with {analytics['weekly_total_minutes']} minutes logged in the past 7 days."
    elif avg >= 50:
        summary = f"Steady progress at {avg}% average mastery across {total} topics, with {analytics['weak_count']} weak topic(s) needing reinforcement."
    else:
        summary = f"Foundation-building phase ({avg}% average mastery). Focus on clearing {analytics['overdue_count']} due/overdue review(s) before adding new load."

    return {
        "engine": "Rule-Based Coach",
        "summary": summary,
        "weak_focus": weak_line,
        "next_steps": next_steps[:3],
        "motivation": "Use 25-50 minute focused blocks with active recall instead of passive re-reading.",
    }


def generate_ai_feedback(settings: Settings, topics: list[Topic], analytics: dict, schedule: dict) -> dict:
    weak_topics = [t for t in topics if t.status == "weak" or t.mastery_score < 55]
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return build_rule_based_feedback(settings, analytics, weak_topics, schedule)

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        snapshot = {
            "student_name": settings.student_name,
            "daily_hours": settings.daily_hours,
            "avg_mastery_pct": analytics["avg_mastery"],
            "total_topics": analytics["total_topics"],
            "weak_topics": [
                {"subject": t.subject, "topic": t.name, "difficulty": t.difficulty, "mastery": t.mastery_score, "next_review": t.next_review_date.isoformat()}
                for t in weak_topics
            ],
            "subject_mastery": analytics["subject_mastery"],
            "weekly_study_minutes": analytics["weekly_total_minutes"],
            "overdue_reviews": analytics["overdue_count"],
            "todays_top_blocks": [
                {"subject": b["subject"], "topic": b["topic_name"], "minutes": b["minutes"], "priority_score": b["priority_score"]}
                for b in schedule["blocks"][:4]
            ],
        }

        prompt = f"""
You are an academic AI study coach analyzing a student's live study planner database.
Return ONLY valid JSON with these exact keys:
- "summary": 1-2 crisp sentences evaluating current progress using the real numbers.
- "weak_focus": 1-2 specific sentences on how to recover weak/overdue topics using spaced repetition & active recall.
- "next_steps": array of exactly 3 short, actionable next-step strings tailored to the subjects & schedule.
- "motivation": 1 short encouraging line.

Student Snapshot JSON:
{json.dumps(snapshot)}
"""
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        raw_text = (response.text or "").strip()
        if raw_text.startswith("```"):
            lines = [ln for ln in raw_text.splitlines() if not ln.strip().startswith("```")]
            raw_text = "\n".join(lines).strip()
        parsed = json.loads(raw_text)
        if not isinstance(parsed.get("next_steps"), list):
            raise ValueError("Invalid JSON shape")
        return {
            "engine": "Gemini 3.5 Flash-Lite",
            "summary": str(parsed.get("summary", "")),
            "weak_focus": str(parsed.get("weak_focus", "")),
            "next_steps": [str(s) for s in parsed["next_steps"][:3]],
            "motivation": str(parsed.get("motivation", "")),
        }
    except Exception:
        return build_rule_based_feedback(settings, analytics, weak_topics, schedule)


# ---------------------------------------------------------
# Routes / REST API
# ---------------------------------------------------------
@app.route("/")
def serve_ui():
    return send_file(os.path.join(BASE_DIR, "index.html"))


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "online",
        "database": DB_ENGINE_LABEL,
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "total_topics": Topic.query.count(),
    })


@app.route("/api/dashboard", methods=["GET"])
def get_dashboard():
    settings = get_or_create_settings()
    topics = Topic.query.order_by(Topic.next_review_date.asc(), Topic.difficulty.desc()).all()
    schedule = generate_daily_schedule(topics, settings.daily_hours, settings.start_time)
    analytics = build_analytics(topics)
    recent_logs = StudyLog.query.order_by(StudyLog.created_at.desc()).limit(10).all()

    return jsonify({
        "today": today_ist().isoformat(),
        "database_engine": DB_ENGINE_LABEL,
        "settings": settings.to_dict(),
        "topics": [t.to_dict() for t in topics],
        "schedule": schedule,
        "analytics": analytics,
        "recent_logs": [l.to_dict() for l in recent_logs],
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
    })


@app.route("/api/settings", methods=["POST"])
def update_settings():
    data = request.get_json(silent=True) or {}
    settings = get_or_create_settings()

    if "student_name" in data and str(data["student_name"]).strip():
        settings.student_name = str(data["student_name"]).strip()[:80]
    if "daily_hours" in data:
        try:
            hours = float(data["daily_hours"])
            if not (0.5 <= hours <= 16.0):
                return jsonify({"error": "Daily hours must be between 0.5 and 16."}), 400
            settings.daily_hours = round(hours, 2)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid daily hours value."}), 400
    if "start_time" in data and str(data["start_time"]).strip():
        settings.start_time = str(data["start_time"]).strip()[:10]

    db.session.commit()
    return jsonify({"message": "Daily plan settings updated!", "settings": settings.to_dict()})


@app.route("/api/topics", methods=["POST"])
def create_topic():
    data = request.get_json(silent=True) or {}
    subject = str(data.get("subject", "")).strip()
    name = str(data.get("name", "")).strip()
    try:
        difficulty = int(data.get("difficulty", 3))
    except (TypeError, ValueError):
        return jsonify({"error": "Difficulty must be an integer from 1 to 5."}), 400

    if not subject or not name:
        return jsonify({"error": "Subject and topic name are required."}), 400
    if not (1 <= difficulty <= 5):
        return jsonify({"error": "Difficulty must be between 1 and 5."}), 400

    topic = Topic(
        subject=subject[:80],
        name=name[:140],
        difficulty=difficulty,
        status="pending",
        mastery_score=0,
        ease_factor=2.5,
        interval_days=0,
        repetitions=0,
        next_review_date=today_ist(),
    )
    db.session.add(topic)
    db.session.commit()
    return jsonify({"message": f"Added '{topic.name}'!", "topic": topic.to_dict()}), 201


@app.route("/api/topics/<int:topic_id>", methods=["DELETE"])
def delete_topic(topic_id: int):
    topic = db.session.get(Topic, topic_id)
    if not topic:
        return jsonify({"error": "Topic not found."}), 404

    for log in StudyLog.query.filter_by(topic_id=topic.id).all():
        log.topic_id = None
    db.session.flush()
    db.session.delete(topic)
    db.session.commit()
    return jsonify({"message": f"Deleted '{topic.name}'."})


@app.route("/api/topics/<int:topic_id>/complete", methods=["POST"])
def complete_topic(topic_id: int):
    topic = db.session.get(Topic, topic_id)
    if not topic:
        return jsonify({"error": "Topic not found."}), 404

    data = request.get_json(silent=True) or {}
    try:
        quality = int(data.get("quality", 3))
        minutes = int(data.get("minutes", 45))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid quality or minutes value."}), 400

    if not (1 <= quality <= 5):
        return jsonify({"error": "Quality rating must be between 1 and 5."}), 400
    minutes = max(5, min(300, minutes))

    sm2_result = apply_sm2(topic, quality)
    topic.total_minutes_studied += minutes

    log = StudyLog(
        topic_id=topic.id,
        subject=topic.subject,
        topic_name=topic.name,
        minutes_studied=minutes,
        quality_rating=quality,
        interval_after=topic.interval_days,
        studied_date=today_ist(),
    )
    db.session.add(log)
    db.session.commit()

    return jsonify({
        "message": f"Completed '{topic.name}' — next review scheduled in {topic.interval_days} day(s).",
        "topic": topic.to_dict(),
        "sm2": sm2_result,
    })


@app.route("/api/ai-feedback", methods=["POST"])
def ai_feedback():
    settings = get_or_create_settings()
    topics = Topic.query.all()
    schedule = generate_daily_schedule(topics, settings.daily_hours, settings.start_time)
    analytics = build_analytics(topics)
    feedback = generate_ai_feedback(settings, topics, analytics, schedule)
    return jsonify(feedback)


@app.route("/api/reset-demo", methods=["POST"])
def reset_demo():
    seed_demo_data(force=True)
    return jsonify({"message": "Sample CSE demo data loaded successfully!"})


with app.app_context():
    db.create_all()
    seed_demo_data(force=False)


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)