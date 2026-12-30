from types import SimpleNamespace

from app.services import blueprint_service


IDEAS = [
    (
        "HealthCare Portal",
        "A healthcare appointment and electronic prescription management system with doctor and patient role-based access",
        "React + FastAPI",
        ("Patient", "Doctor", "Appointment", "Prescription", "MedicalRecord"),
    ),
    (
        "CineSeat Booking",
        "Movie ticket booking platform with interactive seat map, temporary seat lock, and dynamic pricing",
        "Next.js + Node.js + PostgreSQL",
        ("Customer", "Venue", "ShowOrSlot", "SeatReservation", "Booking"),
    ),
    (
        "Campus Events QR",
        "Campus Event & Attendance Management System with QR check-in, club roles, student registration, and real-time analytics",
        "Flutter + Firebase",
        ("Student", "Club", "Event", "Registration", "CheckIn"),
    ),
    (
        "ChurnGuard AI",
        "An AI-powered customer subscription intent prediction platform with churn analytics and automated retention alerts",
        "React + FastAPI + pgvector",
        ("Dataset", "ModelVersion", "Prediction", "Feedback"),
    ),
    (
        "FitTrack Pro",
        "Personal fitness workout tracker with diet logs, calorie counting, exercise plans, and daily streak reminders",
        "React + FastAPI",
        ("Athlete", "WorkoutPlan", "Session", "ExerciseLog", "Streak"),
    ),
    (
        "Wildfire Drone Mesh",
        "Autonomous drone swarm wildfire detection and thermal dispatch coordination",
        "React + FastAPI",
        ("Autonomous", "Drone", "Swarm", "Wildfire"),
    ),
]


def test_all_six_ideas_generate_distinct_idea_specific_diagrams() -> None:
    diagram_keys = (
        "architecture",
        "class_diagram",
        "use_case",
        "er_diagram",
        "sequence",
        "lifecycle",
    )
    by_key: dict[str, set[str]] = {k: set() for k in diagram_keys}

    for title, idea, stack, expected_tokens in IDEAS:
        project = SimpleNamespace(title=title)
        bp = blueprint_service._build_deterministic_blueprint(project, idea, "Students", stack)
        diagrams = bp["diagrams"]

        # Every diagram type must be present and distinct across all 6 ideas
        for k in diagram_keys:
            code = diagrams[k]
            assert isinstance(code, str) and len(code) > 40
            assert code not in by_key[k], f"Duplicate {k} diagram generated for {title}"
            by_key[k].add(code)

        # ER & Class diagrams must include domain-specific entities
        for tok in expected_tokens:
            assert (
                tok in diagrams["er_diagram"] or tok in diagrams["class_diagram"]
            ), f"Expected '{tok}' in ER/Class diagram for {title}"

    # Verify custom preferred stack actually shows up inside architecture & sequence
    movie_bp = blueprint_service._build_deterministic_blueprint(
        SimpleNamespace(title="CineSeat"), IDEAS[1][1], "Moviegoers", "Next.js + Node.js + PostgreSQL"
    )
    assert "Next.js" in movie_bp["diagrams"]["architecture"]
    assert "Node.js" in movie_bp["diagrams"]["sequence"]
    assert "Payment Gateway" in movie_bp["diagrams"]["sequence"]

    qr_bp = blueprint_service._build_deterministic_blueprint(
        SimpleNamespace(title="Campus Events"), IDEAS[2][1], "Students", "Flutter + Firebase"
    )
    assert "Flutter" in qr_bp["diagrams"]["architecture"]
    assert "Firebase" in qr_bp["diagrams"]["sequence"]
    assert "QR" in qr_bp["diagrams"]["lifecycle"]
