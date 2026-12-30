from types import SimpleNamespace
from unittest.mock import patch

from app.core.config import settings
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
        ("Customer", "Venue", "ShowSchedule", "SeatReservation", "TicketBooking"),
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
        assert bp["schema_version"] == blueprint_service.BLUEPRINT_SCHEMA_VERSION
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


def test_same_domain_ideas_still_produce_unique_diagrams() -> None:
    """Two different AI projects must NOT produce identical ER, Class, Use Case, Sequence, or Architecture diagrams."""
    p1 = SimpleNamespace(title="TalentLens AI")
    i1 = "AI resume screener and candidate interview coach with ATS skill matching"
    bp1 = blueprint_service._build_deterministic_blueprint(p1, i1, "Recruiters, Candidates", "")

    p2 = SimpleNamespace(title="LeafGuard AI")
    i2 = "AI crop disease detector from leaf photos with farmer alerts and soil advice"
    bp2 = blueprint_service._build_deterministic_blueprint(p2, i2, "Farmers, Agronomists", "")

    for key in ("architecture", "class_diagram", "use_case", "er_diagram", "sequence", "lifecycle"):
        assert bp1["diagrams"][key] != bp2["diagrams"][key], f"Same-domain {key} collided!"

    assert "Resume" in bp1["diagrams"]["er_diagram"]
    assert "Leaf" in bp2["diagrams"]["er_diagram"] or "Crop" in bp2["diagrams"]["er_diagram"]
    assert "Recruiters" in bp1["diagrams"]["use_case"]
    assert "Farmers" in bp2["diagrams"]["use_case"]


def test_domain_boundaries_avoid_false_collisions() -> None:
    hr_bp = blueprint_service._build_deterministic_blueprint(
        SimpleNamespace(title="PeopleOps"),
        "HR employee leave tracking and monthly payroll slip system",
        "Employees, HR Managers",
        "",
    )
    assert "Employee" in hr_bp["diagrams"]["er_diagram"]
    assert "Warehouse" not in hr_bp["diagrams"]["er_diagram"]

    doc_bp = blueprint_service._build_deterministic_blueprint(
        SimpleNamespace(title="ClinicFlow"),
        "Doctor appointment time slot booking with patient prescriptions",
        "Patients, Doctors",
        "",
    )
    assert "Appointment" in doc_bp["diagrams"]["er_diagram"]
    assert "Patient" in doc_bp["diagrams"]["er_diagram"]

    flight_bp = blueprint_service._build_deterministic_blueprint(
        SimpleNamespace(title="SkyHopper"),
        "Airline flight ticket booking with cabin seat selection and PNR",
        "Travelers, Airline Staff",
        "",
    )
    assert "FlightSchedule" in flight_bp["diagrams"]["er_diagram"]


def test_render_diagram_multi_source_failover() -> None:
    """When primary Kroki POST fails, renderer must automatically fail over to mermaid.ink."""
    code = "flowchart LR\n    FailoverTestA --> FailoverTestB"
    fake_svg = '<svg xmlns="http://www.w3.org/2000/svg"><text>OK</text></svg>'

    class _Resp:
        def __init__(self, status_code: int, text: str) -> None:
            self.status_code = status_code
            self.text = text

    with patch("app.services.blueprint_service.httpx.post", side_effect=RuntimeError("kroki down")), \
         patch("app.services.blueprint_service.httpx.get", return_value=_Resp(200, fake_svg)):
        res = blueprint_service.render_diagram_via_public_api(code)

    assert res["source"] == "mermaid.ink"
    assert "<svg" in res["svg"]


def test_stale_blueprint_auto_refreshes_on_latest_endpoint(client, db_session, monkeypatch) -> None:
    """Projects with old pre-v3 saved blueprints automatically upgrade when fetched via /blueprint/latest."""
    from app.models.governance import ProjectBlueprint

    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "stale@example.com",
            "password": "strongpassword123",
            "full_name": "Stale Tester",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    project_id = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Legacy Dental Clinic", "domain": "healthcare"},
    ).json()["id"]

    # Insert legacy v1 generic blueprint directly into DB
    legacy_bp = {
        "provider": "blueprint_engine",
        "domain_label": "Software Application",
        "diagrams": {
            "architecture": "flowchart LR\n    U --> API",
            "class_diagram": "classDiagram\n    class GenericEntity",
            "use_case": "flowchart LR\n    U --> UC1",
            "er_diagram": "erDiagram\n    User ||--o{ GenericEntity : owns",
            "sequence": "sequenceDiagram\n    User->>API: call",
            "lifecycle": "flowchart TD\n    A --> B",
        },
    }
    db_session.add(
        ProjectBlueprint(
            project_id=project_id,
            idea="Dental clinic appointment scheduling with tooth X-ray uploads and treatment plans",
            target_users="Dentists, Patients",
            preferred_stack="React + FastAPI",
            blueprint_json=legacy_bp,
        )
    )
    db_session.commit()

    latest = client.get(f"/api/v1/projects/{project_id}/blueprint/latest", headers=headers)
    assert latest.status_code == 200, latest.text
    payload = latest.json()
    assert payload["refreshed"] is True
    assert payload["blueprint"]["schema_version"] == blueprint_service.BLUEPRINT_SCHEMA_VERSION
    assert "GenericEntity" not in payload["blueprint"]["diagrams"]["er_diagram"]
    assert "Appointment" in payload["blueprint"]["diagrams"]["er_diagram"]
    assert "Dental" in payload["blueprint"]["diagrams"]["er_diagram"] or "Treatment" in payload["blueprint"]["diagrams"]["er_diagram"]

