import base64
from collections import OrderedDict
import json
import re
from threading import Lock
from typing import Any

from fastapi import HTTPException, status
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.context import Artifact, Decision, Dependency, Requirement, Skill, Task, TestCase
from app.models.enums import (
    ActorType,
    ApprovalState,
    ArtifactType,
    ProposalOperation,
    ProposalStatus,
    ProposerType,
    TargetEntityType,
    TestExecutionStatus,
)
from app.models.governance import ProjectBlueprint, Proposal
from app.models.project import Project
from app.models.user import User
from app.services.audit_service import record_audit_event


def _sanitize_label(text: str, max_len: int = 44) -> str:
    """Make text safe for Mermaid quoted labels."""
    clean = re.sub(r'["`<>\\{}\[\]\n\r]+', " ", text or "").strip()
    clean = re.sub(r"\s+", " ", clean)
    return (clean[:max_len] + "...") if len(clean) > max_len else clean


def _has_any_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(k)}\b", text) for k in keywords)


_STOPWORDS = {
    "a", "an", "the", "and", "or", "for", "with", "from", "into", "onto", "that", "this",
    "these", "those", "your", "our", "their", "using", "based", "built", "build", "create",
    "make", "develop", "app", "application", "system", "platform", "website", "web", "mobile",
    "software", "tool", "project", "portal", "service", "services", "management", "manager",
    "managing", "manage", "solution", "solutions", "powered", "smart", "intelligent", "modern",
    "online", "real", "time", "realtime", "automated", "auto", "full", "stack", "end", "role",
    "roles", "access", "user", "users", "admin", "data", "like", "which", "where", "when",
    "will", "can", "also", "have", "has", "help", "helps", "new", "allow", "allows", "simple",
    "easy", "support", "features", "feature", "etc", "via", "over", "about", "through", "between",
    "multiple", "multi", "across", "custom", "complete", "platform", "dashboard", "digital",
}


def _safe_ident(word: str, fallback: str = "Record") -> str:
    """Convert any word/phrase into a Mermaid-safe PascalCase identifier."""
    parts = re.findall(r"[A-Za-z0-9]+", word or "")
    ident = "".join(p.capitalize() for p in parts[:2])
    if not ident or not ident[0].isalpha():
        return fallback
    return ident[:24]


def _extract_idea_terms(idea: str, max_terms: int = 8) -> list[str]:
    """Extract meaningful domain nouns/terms from the user's raw idea preserving order."""
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9]{2,}", idea or "")
    seen: set[str] = set()
    terms: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in _STOPWORDS or low in seen:
            continue
        seen.add(low)
        terms.append(tok)
        if len(terms) >= max_terms:
            break
    return terms


def _detect_idea_capabilities(idea: str) -> list[str]:
    """Detect concrete technical capabilities explicitly mentioned in the user's idea."""
    low = (idea or "").lower()
    checks: list[tuple[tuple[str, ...], str]] = [
        (("qr", "barcode", "scan"), "QR / Barcode Service"),
        (("payment", "checkout", "stripe", "razorpay", "upi", "billing", "invoice"), "Payment Gateway"),
        (("map", "gps", "location", "route", "routing", "geospatial", "tracking"), "Maps & Location API"),
        (("notification", "alert", "reminder", "email", "sms", "push"), "Notification Worker"),
        (("analytics", "report", "metric", "insight", "chart", "churn", "forecast"), "Analytics Engine"),
        (("ai", "ml", "llm", "rag", "chatbot", "predict", "prediction", "nlp", "recommendation"), "AI / ML Pipeline"),
        (("vision", "camera", "image", "detect", "detection", "photo", "video"), "Computer Vision / Media"),
        (("chat", "websocket", "live", "stream", "streaming", "realtime", "real-time"), "WebSocket Event Bus"),
        (("pdf", "csv", "export", "excel", "certificate"), "Report / PDF Exporter"),
        (("calendar", "schedule", "slot", "booking"), "Scheduling Service"),
        (("audio", "voice", "music", "stem", "mixing", "podcast"), "Audio Processing Engine"),
        (("drone", "sensor", "iot", "telemetry", "arduino", "esp32", "robot"), "Telemetry Ingestion Hub"),
    ]
    found: list[str] = []
    for kws, label in checks:
        if any(re.search(rf"\b{re.escape(k)}\b", low) for k in kws):
            found.append(label)
    return found[:3]


def _extract_feature_phrases(idea: str, max_items: int = 4) -> list[str]:
    """Split an idea sentence into short human-readable feature phrases for use cases / flows."""
    raw = re.sub(r"^(?:a|an|the|build|create)\s+", "", (idea or "").strip(), flags=re.IGNORECASE)
    # Remove leading "<Project> with " to focus on capabilities
    if " with " in raw.lower():
        parts = re.split(r"\bwith\b", raw, maxsplit=1, flags=re.IGNORECASE)
        candidate = parts[1] if len(parts) > 1 else raw
    else:
        candidate = raw
    chunks = re.split(r",|\band\b|;|\.", candidate, flags=re.IGNORECASE)
    phrases: list[str] = []
    for ch in chunks:
        cleaned = _sanitize_label(ch, 34)
        if len(cleaned) >= 4 and cleaned.lower() not in {p.lower() for p in phrases}:
            phrases.append(cleaned[0].upper() + cleaned[1:])
        if len(phrases) >= max_items:
            break
    return phrases


def _detect_domain(idea: str) -> dict[str, Any]:
    lowered = idea.lower()
    if _has_any_keyword(lowered, ("movie", "cinema", "theater", "theatre", "seat", "hotel", "flight", "travel", "parking", "slot")):
        return {
            "key": "booking_travel",
            "label": "Booking & Seat Reservation Platform",
            "entities": ("Customer", "Venue", "ShowOrSlot", "SeatReservation", "Booking"),
            "backend": "FastAPI (Python) with atomic seat locking",
            "frontend": "React + TypeScript (interactive map & checkout)",
            "database": "PostgreSQL + Redis TTL Seat Locks",
            "extra_service": "Seat Lock Cache + Payment Gateway",
            "skills": [("Transactional Locking", 1, 4), ("React Interactive UI", 2, 4), ("Payment Integration", 1, 3), ("Dynamic Pricing Logic", 1, 3)],
            "domain_req": "Live availability map, temporary seat locking, payment, and e-ticket booking",
            "actors": ("Customer", "Venue Admin"),
            "seq_action": "Select seat & initiate booking",
            "seq_service": "Reservation & Lock Service",
            "seq_ext": "Payment Gateway",
            "seq_ext_action": "Authorize payment & confirm PNR",
            "use_cases": ["Browse Venues & Shows", "Inspect Live Seat Map", "Lock Seat with TTL Timer", "Pay & Receive E-Ticket", "Manage Pricing & Schedules", "Verify Ticket at Entry"],
            "flow_steps": ["Search Venue / Show", "View Live Availability", "Hold Seat (Redis TTL)", "Complete Payment", "Generate QR E-Ticket", "Scan Ticket at Gate"],
            "er_fields": [
                ("Customer", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "phone", "")]),
                ("Venue", [("string", "id", "PK"), ("string", "name", ""), ("string", "city", ""), ("int", "capacity", "")]),
                ("ShowOrSlot", [("string", "id", "PK"), ("string", "venue_id", "FK"), ("datetime", "start_time", ""), ("float", "base_price", "")]),
                ("SeatReservation", [("string", "id", "PK"), ("string", "slot_id", "FK"), ("string", "seat_code", ""), ("datetime", "lock_expires_at", "")]),
                ("Booking", [("string", "id", "PK"), ("string", "pnr_code", "UK"), ("float", "amount_paid", ""), ("string", "status", "")]),
            ],
            "er_rels": [
                ("Venue", "ShowOrSlot", "hosts"),
                ("ShowOrSlot", "SeatReservation", "locks"),
                ("Customer", "Booking", "places"),
                ("Booking", "SeatReservation", "confirms"),
            ],
            "class_spec": [
                ("Customer", ["+String id", "+String email", "+String phone"], ["+browseShows()", "+bookSeats()"]),
                ("Venue", ["+String id", "+String name", "+int capacity"], ["+getSeatLayout()", "+updateCapacity()"]),
                ("ShowOrSlot", ["+String id", "+DateTime startTime", "+float basePrice"], ["+getAvailableSeats()", "+calcPrice()"]),
                ("SeatReservation", ["+String seatCode", "+DateTime lockExpiresAt"], ["+acquireLock()", "+releaseLock()"]),
                ("Booking", ["+String pnrCode", "+float amountPaid", "+String status"], ["+confirmPayment()", "+issueETicket()"]),
            ],
            "class_rels": [
                ("Venue", "ShowOrSlot", "1", "*", "schedules"),
                ("ShowOrSlot", "SeatReservation", "1", "*", "tracks"),
                ("Customer", "Booking", "1", "*", "creates"),
                ("Booking", "SeatReservation", "1", "*", "includes"),
            ],
        }
    if _has_any_keyword(lowered, ("fitness", "workout", "gym", "diet", "calorie", "nutrition", "exercise", "streak", "running")):
        return {
            "key": "fitness",
            "label": "Fitness & Workout Tracker App",
            "entities": ("Athlete", "WorkoutPlan", "Session", "ExerciseLog", "Streak"),
            "backend": "FastAPI (Python) with scheduled reminders",
            "frontend": "React + TypeScript (mobile-first logger)",
            "database": "PostgreSQL (plans, logs & nutrition history)",
            "extra_service": "Reminder Scheduler + Progress Charts",
            "skills": [("Mobile-First Forms", 2, 4), ("Time-Series Queries", 1, 4), ("Push / Email Reminders", 1, 3), ("Data Visualization", 2, 4)],
            "domain_req": "Workout plans, set/rep logging, calorie tracking, and streak reminders",
            "actors": ("Athlete", "Coach / Trainer"),
            "seq_action": "Log workout sets & calories",
            "seq_service": "Progress & Streak Service",
            "seq_ext": "Reminder Scheduler",
            "seq_ext_action": "Update streak & schedule nudge",
            "use_cases": ["Set Fitness Goal & Plan", "Log Sets, Reps & Weight", "Track Meals & Calories", "View Streak & PR Charts", "Assign Coaching Plans", "Send Daily Workout Reminders"],
            "flow_steps": ["Choose Goal & Plan", "Start Workout Session", "Log Sets / Reps / Meals", "Calculate Volume & PRs", "Update Daily Streak", "Trigger Next Reminder"],
            "er_fields": [
                ("Athlete", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "goal", ""), ("float", "height_cm", "")]),
                ("WorkoutPlan", [("string", "id", "PK"), ("string", "name", ""), ("string", "difficulty", ""), ("int", "days_per_week", "")]),
                ("Session", [("string", "id", "PK"), ("string", "athlete_id", "FK"), ("datetime", "started_at", ""), ("int", "duration_min", "")]),
                ("ExerciseLog", [("string", "id", "PK"), ("string", "session_id", "FK"), ("string", "exercise", ""), ("int", "sets", ""), ("float", "weight_kg", "")]),
                ("Streak", [("string", "id", "PK"), ("string", "athlete_id", "FK"), ("int", "current_days", ""), ("int", "best_days", "")]),
            ],
            "er_rels": [
                ("Athlete", "WorkoutPlan", "follows"),
                ("Athlete", "Session", "completes"),
                ("Session", "ExerciseLog", "records"),
                ("Athlete", "Streak", "maintains"),
            ],
            "class_spec": [
                ("Athlete", ["+String id", "+String goal", "+float heightCm"], ["+startSession()", "+viewProgress()"]),
                ("WorkoutPlan", ["+String name", "+String difficulty", "+int daysPerWeek"], ["+addExercise()", "+clonePlan()"]),
                ("Session", ["+DateTime startedAt", "+int durationMin"], ["+finishSession()", "+calcCalories()"]),
                ("ExerciseLog", ["+String exercise", "+int sets", "+int reps", "+float weightKg"], ["+calcVolume()", "+isPersonalRecord()"]),
                ("Streak", ["+int currentDays", "+int bestDays"], ["+increment()", "+scheduleReminder()"]),
            ],
            "class_rels": [
                ("Athlete", "Session", "1", "*", "performs"),
                ("WorkoutPlan", "Session", "1", "*", "guides"),
                ("Session", "ExerciseLog", "1", "*", "contains"),
                ("Athlete", "Streak", "1", "1", "tracks"),
            ],
        }
    if _has_any_keyword(lowered, ("ecommerce", "e-commerce", "shop", "store", "marketplace", "cart", "checkout")):
        return {
            "key": "ecommerce",
            "label": "E-Commerce Platform",
            "entities": ("Customer", "Product", "CartItem", "Order", "Payment"),
            "backend": "FastAPI (Python) or Node/Express",
            "frontend": "React + TypeScript + Vite",
            "database": "PostgreSQL (ACID orders & inventory)",
            "extra_service": "Payment Gateway + Redis Cache",
            "skills": [("React & TypeScript", 2, 4), ("FastAPI REST Design", 2, 4), ("PostgreSQL Transactions", 1, 4), ("Payment Security", 1, 3)],
            "domain_req": "Product catalog, shopping cart, and checkout order flow",
            "actors": ("Shopper", "Store Seller"),
            "seq_action": "Add product to cart & checkout",
            "seq_service": "Order & Inventory Service",
            "seq_ext": "Payment Gateway",
            "seq_ext_action": "Charge card & return webhook",
            "use_cases": ["Search & Filter Catalog", "Manage Shopping Cart", "Checkout & Pay Online", "Track Order Shipment", "Manage Product Stock", "Process Refunds & Coupons"],
            "flow_steps": ["Browse Catalog", "Add Items to Cart", "Validate Stock & Total", "Process Payment", "Confirm Order & Invoice", "Dispatch Shipment"],
            "er_fields": [
                ("Customer", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "shipping_addr", "")]),
                ("Product", [("string", "id", "PK"), ("string", "sku", "UK"), ("float", "price", ""), ("int", "stock_qty", "")]),
                ("CartItem", [("string", "id", "PK"), ("string", "customer_id", "FK"), ("string", "product_id", "FK"), ("int", "quantity", "")]),
                ("Order", [("string", "id", "PK"), ("string", "customer_id", "FK"), ("float", "total_amount", ""), ("string", "status", "")]),
                ("Payment", [("string", "id", "PK"), ("string", "order_id", "FK"), ("string", "provider_ref", ""), ("string", "status", "")]),
            ],
            "er_rels": [
                ("Customer", "CartItem", "adds"),
                ("Product", "CartItem", "referenced_in"),
                ("Customer", "Order", "places"),
                ("Order", "Payment", "paid_by"),
            ],
            "class_spec": [
                ("Customer", ["+String id", "+String email", "+String shippingAddr"], ["+addToCart()", "+checkout()"]),
                ("Product", ["+String sku", "+float price", "+int stockQty"], ["+reserveStock()", "+updatePrice()"]),
                ("CartItem", ["+int quantity"], ["+calcSubtotal()"]),
                ("Order", ["+float totalAmount", "+String status"], ["+confirm()", "+cancel()"]),
                ("Payment", ["+String providerRef", "+String status"], ["+authorize()", "+refund()"]),
            ],
            "class_rels": [
                ("Customer", "Order", "1", "*", "places"),
                ("Customer", "CartItem", "1", "*", "holds"),
                ("Product", "CartItem", "1", "*", "listed_in"),
                ("Order", "Payment", "1", "1", "settled_by"),
            ],
        }
    if _has_any_keyword(lowered, ("health", "hospital", "doctor", "patient", "clinic", "medical", "appointment", "prescription")):
        return {
            "key": "healthcare",
            "label": "Healthcare Management System",
            "entities": ("Patient", "Doctor", "Appointment", "Prescription", "MedicalRecord"),
            "backend": "FastAPI (Python) with strict RBAC",
            "frontend": "React + TypeScript (accessible UI)",
            "database": "PostgreSQL (encrypted PII & audit logs)",
            "extra_service": "Email/SMS Reminder Worker + RBAC",
            "skills": [("FastAPI RBAC Security", 2, 4), ("PostgreSQL Schema Design", 2, 4), ("Privacy & Compliance", 1, 3), ("React Forms & A11y", 2, 4)],
            "domain_req": "Appointment booking, patient records, and role-gated access",
            "actors": ("Patient", "Doctor"),
            "seq_action": "Book appointment & view EHR",
            "seq_service": "Appointment & EHR Service",
            "seq_ext": "SMS/Email Reminder Worker",
            "seq_ext_action": "Send appointment confirmation",
            "use_cases": ["Register Patient Profile", "Search Doctors by Specialty", "Book / Reschedule Appointment", "Issue E-Prescription", "View Encrypted Medical History", "Send Visit Reminders"],
            "flow_steps": ["Patient Picks Specialty", "Select Doctor Time Slot", "Confirm Appointment", "Doctor Consultation", "Issue E-Prescription", "Follow-Up Reminder"],
            "er_fields": [
                ("Patient", [("string", "id", "PK"), ("string", "email", "UK"), ("date", "dob", ""), ("string", "blood_group", "")]),
                ("Doctor", [("string", "id", "PK"), ("string", "specialty", ""), ("string", "license_no", "UK")]),
                ("Appointment", [("string", "id", "PK"), ("string", "patient_id", "FK"), ("string", "doctor_id", "FK"), ("datetime", "scheduled_at", ""), ("string", "status", "")]),
                ("Prescription", [("string", "id", "PK"), ("string", "appointment_id", "FK"), ("string", "medication", ""), ("string", "dosage", "")]),
                ("MedicalRecord", [("string", "id", "PK"), ("string", "patient_id", "FK"), ("string", "diagnosis", ""), ("datetime", "recorded_at", "")]),
            ],
            "er_rels": [
                ("Patient", "Appointment", "books"),
                ("Doctor", "Appointment", "conducts"),
                ("Appointment", "Prescription", "issues"),
                ("Patient", "MedicalRecord", "owns"),
            ],
            "class_spec": [
                ("Patient", ["+String id", "+Date dob", "+String bloodGroup"], ["+bookAppointment()", "+viewRecords()"]),
                ("Doctor", ["+String id", "+String specialty", "+String licenseNo"], ["+setAvailability()", "+issuePrescription()"]),
                ("Appointment", ["+DateTime scheduledAt", "+String status"], ["+confirm()", "+reschedule()"]),
                ("Prescription", ["+String medication", "+String dosage"], ["+exportPdf()"]),
                ("MedicalRecord", ["+String diagnosis", "+DateTime recordedAt"], ["+appendNote()"]),
            ],
            "class_rels": [
                ("Patient", "Appointment", "1", "*", "schedules"),
                ("Doctor", "Appointment", "1", "*", "handles"),
                ("Appointment", "Prescription", "1", "*", "generates"),
                ("Patient", "MedicalRecord", "1", "*", "accumulates"),
            ],
        }
    if _has_any_keyword(lowered, ("finance", "fintech", "expense", "budget", "bank", "invoice", "wallet", "stock")):
        return {
            "key": "fintech",
            "label": "FinTech / Expense Analytics App",
            "entities": ("User", "Account", "Transaction", "Budget", "Alert"),
            "backend": "FastAPI (Python) with Decimal precision",
            "frontend": "React + TypeScript (charts & reports)",
            "database": "PostgreSQL (double-entry ledger)",
            "extra_service": "CSV/PDF Exporter + Alert Scheduler",
            "skills": [("PostgreSQL Ledger Design", 1, 4), ("FastAPI Security", 2, 4), ("Data Visualization", 2, 4), ("Automated Testing", 2, 4)],
            "domain_req": "Account tracking, categorized transactions, and budget alerts",
            "actors": ("Account Holder", "Financial Analyst"),
            "seq_action": "Record expense & evaluate budget",
            "seq_service": "Ledger & Budget Service",
            "seq_ext": "Alert Scheduler",
            "seq_ext_action": "Trigger overspend notification",
            "use_cases": ["Link Bank / Wallet Accounts", "Record Income & Expenses", "Categorize & Tag Spend", "Set Monthly Category Budgets", "Receive Overspend Alerts", "Export Tax / PDF Statements"],
            "flow_steps": ["Add Account", "Import / Log Transaction", "Auto-Categorize Entry", "Recalculate Balance", "Check Budget Threshold", "Notify or Export Report"],
            "er_fields": [
                ("User", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "currency", "")]),
                ("Account", [("string", "id", "PK"), ("string", "user_id", "FK"), ("decimal", "balance", ""), ("string", "kind", "")]),
                ("Transaction", [("string", "id", "PK"), ("string", "account_id", "FK"), ("decimal", "amount", ""), ("string", "category", ""), ("datetime", "occurred_at", "")]),
                ("Budget", [("string", "id", "PK"), ("string", "category", ""), ("decimal", "limit_amount", ""), ("string", "period", "")]),
                ("Alert", [("string", "id", "PK"), ("string", "budget_id", "FK"), ("string", "message", ""), ("datetime", "triggered_at", "")]),
            ],
            "er_rels": [
                ("User", "Account", "owns"),
                ("Account", "Transaction", "records"),
                ("User", "Budget", "defines"),
                ("Budget", "Alert", "triggers"),
            ],
            "class_spec": [
                ("Account", ["+String id", "+Decimal balance", "+String kind"], ["+postEntry()", "+getBalance()"]),
                ("Transaction", ["+Decimal amount", "+String category", "+DateTime occurredAt"], ["+categorize()", "+reconcile()"]),
                ("Budget", ["+String category", "+Decimal limitAmount", "+String period"], ["+computeUtilization()", "+isExceeded()"]),
                ("Alert", ["+String message", "+DateTime triggeredAt"], ["+dispatch()"]),
            ],
            "class_rels": [
                ("Account", "Transaction", "1", "*", "contains"),
                ("Budget", "Alert", "1", "*", "fires"),
                ("Budget", "Transaction", "1", "*", "monitors"),
            ],
        }
    if _has_any_keyword(lowered, ("food", "delivery", "restaurant", "courier", "logistics", "driver")):
        return {
            "key": "delivery",
            "label": "Delivery & Logistics Platform",
            "entities": ("Customer", "Vendor", "Order", "Courier", "Shipment"),
            "backend": "FastAPI + WebSockets",
            "frontend": "React + TypeScript (live tracking UI)",
            "database": "PostgreSQL + PostGIS",
            "extra_service": "Maps/Routing API + Push Notifications",
            "skills": [("REST & WebSockets", 2, 4), ("PostgreSQL Geospatial", 1, 3), ("Order State Machines", 2, 4), ("React Real-Time UI", 2, 4)],
            "domain_req": "Order dispatch, courier assignment, and live delivery status",
            "actors": ("Customer", "Courier"),
            "seq_action": "Place order & request dispatch",
            "seq_service": "Dispatch & Tracking Service",
            "seq_ext": "Maps / Routing API",
            "seq_ext_action": "Assign nearest driver & ETA",
            "use_cases": ["Browse Menus / Vendors", "Place Delivery Order", "Assign Nearest Courier", "Stream Live GPS Tracking", "Upload Proof of Delivery", "Rate Driver & Vendor"],
            "flow_steps": ["Browse Vendor", "Place & Pay Order", "Vendor Accepts Order", "Dispatch Nearest Courier", "Live GPS Tracking", "Deliver & Capture Proof"],
            "er_fields": [
                ("Customer", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "address", "")]),
                ("Vendor", [("string", "id", "PK"), ("string", "name", ""), ("string", "geo_point", "")]),
                ("Order", [("string", "id", "PK"), ("string", "customer_id", "FK"), ("string", "vendor_id", "FK"), ("float", "total", ""), ("string", "status", "")]),
                ("Courier", [("string", "id", "PK"), ("string", "vehicle", ""), ("float", "lat", ""), ("float", "lng", "")]),
                ("Shipment", [("string", "id", "PK"), ("string", "order_id", "FK"), ("string", "courier_id", "FK"), ("int", "eta_min", "")]),
            ],
            "er_rels": [
                ("Customer", "Order", "places"),
                ("Vendor", "Order", "fulfills"),
                ("Order", "Shipment", "tracked_by"),
                ("Courier", "Shipment", "delivers"),
            ],
            "class_spec": [
                ("Order", ["+String id", "+float total", "+String status"], ["+accept()", "+markReady()"]),
                ("Vendor", ["+String name", "+String geoPoint"], ["+toggleOpen()", "+updateMenu()"]),
                ("Courier", ["+String vehicle", "+float lat", "+float lng"], ["+updateLocation()", "+acceptJob()"]),
                ("Shipment", ["+int etaMin", "+String proofUrl"], ["+calcEta()", "+completeDelivery()"]),
            ],
            "class_rels": [
                ("Vendor", "Order", "1", "*", "prepares"),
                ("Order", "Shipment", "1", "1", "dispatches"),
                ("Courier", "Shipment", "1", "*", "carries"),
            ],
        }
    if _has_any_keyword(lowered, ("ai", "ml", "rag", "chatbot", "llm", "assistant", "prediction", "predict", "nlp", "recommendation", "intent", "churn")):
        return {
            "key": "ai_ml",
            "label": "AI / ML Powered Application",
            "entities": ("User", "Dataset", "ModelVersion", "Prediction", "Feedback"),
            "backend": "Python + FastAPI (async inference API)",
            "frontend": "React + TypeScript (interactive dashboard)",
            "database": "PostgreSQL + pgvector (records & embeddings)",
            "extra_service": "LLM / ML Inference Pipeline",
            "skills": [("Python & FastAPI", 2, 4), ("ML / Prompt Engineering", 2, 4), ("Vector Retrieval (pgvector)", 1, 4), ("Model Evaluation Metrics", 1, 3)],
            "domain_req": "AI/ML inference endpoint with input validation and feedback logging",
            "actors": ("End User", "ML Engineer"),
            "seq_action": "Submit features / prompt for inference",
            "seq_service": "ML / AI Inference Service",
            "seq_ext": "Model Pipeline / Vector DB",
            "seq_ext_action": "Compute score & explanation",
            "use_cases": ["Upload Training Dataset", "Trigger Model Evaluation", "Request Live Prediction", "Inspect Confidence & Features", "Submit Human Feedback", "Monitor Drift Metrics"],
            "flow_steps": ["Ingest & Clean Data", "Extract Features / Embeddings", "Run Inference Model", "Return Score & Explanation", "Capture User Feedback", "Evaluate & Retrain"],
            "er_fields": [
                ("User", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "role", "")]),
                ("Dataset", [("string", "id", "PK"), ("string", "source_uri", ""), ("int", "row_count", "")]),
                ("ModelVersion", [("string", "id", "PK"), ("string", "algorithm", ""), ("float", "accuracy", ""), ("string", "status", "")]),
                ("Prediction", [("string", "id", "PK"), ("string", "model_id", "FK"), ("float", "confidence", ""), ("json", "output_json", "")]),
                ("Feedback", [("string", "id", "PK"), ("string", "prediction_id", "FK"), ("string", "corrected_label", "")]),
            ],
            "er_rels": [
                ("User", "Dataset", "uploads"),
                ("Dataset", "ModelVersion", "trains"),
                ("ModelVersion", "Prediction", "produces"),
                ("Prediction", "Feedback", "evaluated_by"),
            ],
            "class_spec": [
                ("Dataset", ["+String sourceUri", "+int rowCount"], ["+validateSchema()", "+splitTrainTest()"]),
                ("ModelVersion", ["+String algorithm", "+float accuracy"], ["+train()", "+evaluate()"]),
                ("Prediction", ["+float confidence", "+JSON outputJson"], ["+explain()"]),
                ("Feedback", ["+String correctedLabel", "+String notes"], ["+flagForRetrain()"]),
            ],
            "class_rels": [
                ("Dataset", "ModelVersion", "1", "*", "feeds"),
                ("ModelVersion", "Prediction", "1", "*", "generates"),
                ("Prediction", "Feedback", "1", "0..1", "collects"),
            ],
        }
    if _has_any_keyword(lowered, ("chat", "social", "message", "messaging", "community", "forum", "feed", "channel")):
        return {
            "key": "social",
            "label": "Social / Real-Time Messaging App",
            "entities": ("User", "Channel", "Message", "Reaction", "Notification"),
            "backend": "FastAPI + WebSockets",
            "frontend": "React + TypeScript (real-time UI)",
            "database": "PostgreSQL + Redis Pub/Sub",
            "extra_service": "Media Storage + Moderation Queue",
            "skills": [("WebSockets & Async IO", 1, 4), ("React State Management", 2, 4), ("PostgreSQL Indexing", 2, 4), ("Auth & Rate Limiting", 1, 3)],
            "domain_req": "Real-time messaging, thread history, and notification delivery",
            "actors": ("Member", "Moderator"),
            "seq_action": "Publish message to channel",
            "seq_service": "WebSocket Messaging Hub",
            "seq_ext": "Redis Pub/Sub",
            "seq_ext_action": "Broadcast to online subscribers",
            "use_cases": ["Create Channels & Threads", "Send Real-Time Messages", "React & Share Media", "Receive Mention Alerts", "Search Message History", "Moderate Flagged Content"],
            "flow_steps": ["Join Channel Socket", "Compose Message / Media", "Validate & Rate-Limit", "Persist to Database", "Broadcast via Pub/Sub", "Push Unread Alerts"],
            "er_fields": [
                ("User", [("string", "id", "PK"), ("string", "handle", "UK"), ("string", "avatar_url", "")]),
                ("Channel", [("string", "id", "PK"), ("string", "name", ""), ("bool", "is_private", "")]),
                ("Message", [("string", "id", "PK"), ("string", "channel_id", "FK"), ("string", "author_id", "FK"), ("text", "body", ""), ("datetime", "sent_at", "")]),
                ("Reaction", [("string", "id", "PK"), ("string", "message_id", "FK"), ("string", "emoji", "")]),
                ("Notification", [("string", "id", "PK"), ("string", "user_id", "FK"), ("bool", "is_read", "")]),
            ],
            "er_rels": [
                ("Channel", "Message", "contains"),
                ("User", "Message", "authors"),
                ("Message", "Reaction", "receives"),
                ("User", "Notification", "reads"),
            ],
            "class_spec": [
                ("User", ["+String handle", "+String avatarUrl"], ["+joinChannel()", "+sendMessage()"]),
                ("Channel", ["+String name", "+bool isPrivate"], ["+broadcast()", "+addMember()"]),
                ("Message", ["+String body", "+DateTime sentAt"], ["+edit()", "+addReaction()"]),
                ("Notification", ["+bool isRead"], ["+markRead()"]),
            ],
            "class_rels": [
                ("User", "Message", "1", "*", "writes"),
                ("Channel", "Message", "1", "*", "stores"),
                ("Message", "Reaction", "1", "*", "has"),
            ],
        }
    if _has_any_keyword(lowered, ("event", "campus", "qr", "attendance", "club", "registration", "ticket", "conference")):
        return {
            "key": "events",
            "label": "Event & Attendance Management System",
            "entities": ("Student", "Club", "Event", "Registration", "CheckIn"),
            "backend": "FastAPI (Python) with QR Token Verification",
            "frontend": "React + TypeScript (QR scanner & organizer dashboard)",
            "database": "PostgreSQL (events, registrations & check-in logs)",
            "extra_service": "Signed QR Generator + Email Ticket Service",
            "skills": [("QR & Camera APIs", 1, 4), ("FastAPI Auth & RBAC", 2, 4), ("PostgreSQL Aggregation", 2, 4), ("Real-Time Dashboards", 1, 4)],
            "domain_req": "Event creation, student registration, QR check-in, and attendance analytics",
            "actors": ("Student", "Club Organizer"),
            "seq_action": "Scan QR pass at event gate",
            "seq_service": "QR Check-In Service",
            "seq_ext": "Signed QR Verifier",
            "seq_ext_action": "Verify token & prevent double scan",
            "use_cases": ["Publish Campus Event", "Register & Issue QR Pass", "Scan QR at Check-In Gate", "Prevent Duplicate Entry", "View Attendance Analytics", "Export CSV Attendance Sheet"],
            "flow_steps": ["Club Creates Event", "Student Registers Online", "Issue Signed QR Pass", "Scan QR at Venue Gate", "Record Attendance Log", "Live Analytics Dashboard"],
            "er_fields": [
                ("Student", [("string", "id", "PK"), ("string", "roll_no", "UK"), ("string", "email", "UK"), ("string", "department", "")]),
                ("Club", [("string", "id", "PK"), ("string", "name", "UK"), ("string", "coordinator", "")]),
                ("Event", [("string", "id", "PK"), ("string", "club_id", "FK"), ("string", "venue", ""), ("datetime", "start_time", ""), ("int", "capacity", "")]),
                ("Registration", [("string", "id", "PK"), ("string", "event_id", "FK"), ("string", "student_id", "FK"), ("string", "qr_token", "UK")]),
                ("CheckIn", [("string", "id", "PK"), ("string", "registration_id", "FK"), ("datetime", "scanned_at", ""), ("string", "verified_by", "")]),
            ],
            "er_rels": [
                ("Club", "Event", "organizes"),
                ("Event", "Registration", "accepts"),
                ("Student", "Registration", "submits"),
                ("Registration", "CheckIn", "verified_by"),
            ],
            "class_spec": [
                ("Student", ["+String rollNo", "+String department"], ["+registerForEvent()", "+showQrPass()"]),
                ("Club", ["+String name", "+String coordinator"], ["+createEvent()", "+exportAttendance()"]),
                ("Event", ["+String venue", "+DateTime startTime", "+int capacity"], ["+checkCapacity()", "+getAnalytics()"]),
                ("Registration", ["+String qrToken", "+DateTime registeredAt"], ["+generateQr()", "+validateToken()"]),
                ("CheckIn", ["+DateTime scannedAt", "+String verifiedBy"], ["+markPresent()"]),
            ],
            "class_rels": [
                ("Club", "Event", "1", "*", "hosts"),
                ("Event", "Registration", "1", "*", "collects"),
                ("Student", "Registration", "1", "*", "holds"),
                ("Registration", "CheckIn", "1", "0..1", "logs"),
            ],
        }
    if _has_any_keyword(lowered, ("iot", "sensor", "hardware", "arduino", "esp32", "raspberry", "telemetry", "device")):
        return {
            "key": "iot",
            "label": "IoT Telemetry & Monitoring System",
            "entities": ("Operator", "Device", "SensorReading", "AlertRule", "AlertEvent"),
            "backend": "FastAPI + MQTT / WebSocket Ingestion",
            "frontend": "React + TypeScript (live telemetry dashboard)",
            "database": "PostgreSQL / TimescaleDB",
            "extra_service": "MQTT Broker + Threshold Alert Worker",
            "skills": [("MQTT & Ingestion APIs", 1, 4), ("Time-Series SQL", 1, 4), ("Real-Time Charts", 2, 4), ("Device Security", 1, 3)],
            "domain_req": "Device registration, live sensor ingestion, and threshold alert rules",
            "actors": ("Operator", "IoT Device"),
            "seq_action": "Publish sensor telemetry packet",
            "seq_service": "Telemetry Ingestion API",
            "seq_ext": "MQTT Broker / Alert Worker",
            "seq_ext_action": "Evaluate rule & push alert",
            "use_cases": ["Provision & Pair Devices", "Ingest Live Telemetry", "Plot Time-Series Metrics", "Configure Threshold Rules", "Acknowledge Critical Alerts", "Send OTA Firmware Updates"],
            "flow_steps": ["Pair Device Credentials", "Stream Sensor Packets", "Persist Time-Series Data", "Evaluate Alert Rules", "Trigger Incident Alert", "Operator Acknowledges"],
            "er_fields": [
                ("Operator", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "role", "")]),
                ("Device", [("string", "id", "PK"), ("string", "serial_no", "UK"), ("string", "firmware", ""), ("bool", "online", "")]),
                ("SensorReading", [("string", "id", "PK"), ("string", "device_id", "FK"), ("string", "metric", ""), ("float", "value", ""), ("datetime", "recorded_at", "")]),
                ("AlertRule", [("string", "id", "PK"), ("string", "metric", ""), ("string", "operator", ""), ("float", "threshold", "")]),
                ("AlertEvent", [("string", "id", "PK"), ("string", "rule_id", "FK"), ("string", "severity", ""), ("datetime", "acked_at", "")]),
            ],
            "er_rels": [
                ("Operator", "Device", "manages"),
                ("Device", "SensorReading", "emits"),
                ("Device", "AlertRule", "evaluated_by"),
                ("AlertRule", "AlertEvent", "raises"),
            ],
            "class_spec": [
                ("Device", ["+String serialNo", "+String firmware", "+bool online"], ["+publishReading()", "+heartbeat()"]),
                ("SensorReading", ["+String metric", "+float value", "+DateTime recordedAt"], ["+isAnomalous()"]),
                ("AlertRule", ["+String operator", "+float threshold"], ["+evaluate(value)"]),
                ("AlertEvent", ["+String severity", "+DateTime ackedAt"], ["+acknowledge()"]),
            ],
            "class_rels": [
                ("Device", "SensorReading", "1", "*", "streams"),
                ("AlertRule", "AlertEvent", "1", "*", "triggers"),
                ("Device", "AlertEvent", "1", "*", "reports"),
            ],
        }
    if _has_any_keyword(lowered, ("inventory", "library", "book", "asset", "warehouse", "employee", "hr", "crm")):
        return {
            "key": "inventory",
            "label": "Inventory & Operations Management System",
            "entities": ("Staff", "Warehouse", "Product", "StockMovement", "Supplier"),
            "backend": "FastAPI (Python) with Role Guards",
            "frontend": "React + TypeScript (searchable catalog & reports)",
            "database": "PostgreSQL (ACID stock ledger)",
            "extra_service": "Barcode/CSV Importer + Low-Stock Alerts",
            "skills": [("SQL Transactions", 2, 4), ("FastAPI Validation", 2, 4), ("Search & Pagination", 2, 4), ("Reporting Exports", 1, 3)],
            "domain_req": "Catalog management, issue/return movements, and stock reporting",
            "actors": ("Staff Member", "Supplier"),
            "seq_action": "Scan item & log stock movement",
            "seq_service": "Inventory Ledger Service",
            "seq_ext": "Low-Stock Alert Worker",
            "seq_ext_action": "Flag reorder if below threshold",
            "use_cases": ["Catalog SKUs & Locations", "Log Issue / Return Stock", "Import CSV / Barcode Scans", "Track Low-Stock Thresholds", "Generate Purchase Orders", "Export Audit Ledger"],
            "flow_steps": ["Receive Supplier Stock", "Scan Barcode / SKU", "Update Stock Ledger", "Monitor Reorder Levels", "Issue / Checkout Item", "Reconcile Audit Report"],
            "er_fields": [
                ("Warehouse", [("string", "id", "PK"), ("string", "name", ""), ("string", "location", "")]),
                ("Product", [("string", "id", "PK"), ("string", "sku", "UK"), ("int", "quantity", ""), ("int", "reorder_level", "")]),
                ("StockMovement", [("string", "id", "PK"), ("string", "product_id", "FK"), ("int", "delta", ""), ("string", "reason", ""), ("datetime", "moved_at", "")]),
                ("Supplier", [("string", "id", "PK"), ("string", "name", ""), ("string", "contact_email", "")]),
            ],
            "er_rels": [
                ("Warehouse", "Product", "stores"),
                ("Supplier", "Product", "supplies"),
                ("Product", "StockMovement", "logs"),
            ],
            "class_spec": [
                ("Warehouse", ["+String name", "+String location"], ["+getInventoryValue()"]),
                ("Product", ["+String sku", "+int quantity", "+int reorderLevel"], ["+adjustStock()", "+needsReorder()"]),
                ("StockMovement", ["+int delta", "+String reason"], ["+commit()"]),
                ("Supplier", ["+String name", "+String contactEmail"], ["+createPurchaseOrder()"]),
            ],
            "class_rels": [
                ("Warehouse", "Product", "1", "*", "holds"),
                ("Product", "StockMovement", "1", "*", "records"),
                ("Supplier", "Product", "1", "*", "provides"),
            ],
        }
    if _has_any_keyword(lowered, ("edu", "edtech", "lms", "course", "quiz", "exam", "learning")):
        return {
            "key": "edtech",
            "label": "EdTech / Learning Platform",
            "entities": ("Student", "Instructor", "Course", "Lesson", "QuizAttempt"),
            "backend": "FastAPI (Python)",
            "frontend": "React + TypeScript",
            "database": "PostgreSQL",
            "extra_service": "Content Storage + Analytics Engine",
            "skills": [("React Component Design", 2, 4), ("FastAPI CRUD & Auth", 2, 4), ("SQL Analytics Queries", 1, 3), ("Automated Testing", 1, 3)],
            "domain_req": "Course enrollment, lesson progress tracking, and quiz evaluation",
            "actors": ("Student", "Instructor"),
            "seq_action": "Submit quiz answers for grading",
            "seq_service": "Course & Grading Service",
            "seq_ext": "Progress Analytics Engine",
            "seq_ext_action": "Update mastery score & badge",
            "use_cases": ["Publish Course & Lessons", "Enroll in Learning Path", "Stream Video Lessons", "Attempt Timed Quizzes", "View Mastery Analytics", "Issue Completion Certificate"],
            "flow_steps": ["Browse & Enroll Course", "Watch Lesson Modules", "Attempt Practice Quiz", "Auto-Grade Submission", "Update Progress Bar", "Issue Certificate"],
            "er_fields": [
                ("Student", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "cohort", "")]),
                ("Instructor", [("string", "id", "PK"), ("string", "name", ""), ("string", "bio", "")]),
                ("Course", [("string", "id", "PK"), ("string", "instructor_id", "FK"), ("string", "title", ""), ("string", "level", "")]),
                ("Lesson", [("string", "id", "PK"), ("string", "course_id", "FK"), ("string", "video_url", ""), ("int", "duration_min", "")]),
                ("QuizAttempt", [("string", "id", "PK"), ("string", "student_id", "FK"), ("float", "score", ""), ("datetime", "submitted_at", "")]),
            ],
            "er_rels": [
                ("Instructor", "Course", "teaches"),
                ("Course", "Lesson", "includes"),
                ("Student", "Course", "enrolls_in"),
                ("Student", "QuizAttempt", "submits"),
            ],
            "class_spec": [
                ("Student", ["+String id", "+String cohort"], ["+enroll()", "+attemptQuiz()"]),
                ("Instructor", ["+String name", "+String bio"], ["+publishCourse()", "+gradeEssay()"]),
                ("Course", ["+String title", "+String level"], ["+calcCompletion()"]),
                ("Lesson", ["+String videoUrl", "+int durationMin"], ["+markComplete()"]),
                ("QuizAttempt", ["+float score", "+DateTime submittedAt"], ["+autoGrade()"]),
            ],
            "class_rels": [
                ("Instructor", "Course", "1", "*", "authors"),
                ("Course", "Lesson", "1", "*", "contains"),
                ("Student", "QuizAttempt", "1", "*", "records"),
            ],
        }

    # Dynamic custom domain built DIRECTLY from the user's idea keywords & phrases!
    terms = _extract_idea_terms(idea, max_terms=6)
    e2 = _safe_ident(terms[0], "ProjectRecord") if len(terms) > 0 else "ProjectRecord"
    e3 = _safe_ident(terms[1], "WorkflowItem") if len(terms) > 1 else "WorkflowItem"
    e4 = _safe_ident(terms[2], "ActivityEvent") if len(terms) > 2 else "ActivityEvent"
    e5 = _safe_ident(terms[3], "Report") if len(terms) > 3 else "Report"
    if e3 == e2:
        e3 = f"{e2}Detail"
    if e4 in (e2, e3):
        e4 = f"{e2}Log"
    if e5 in (e2, e3, e4):
        e5 = f"{e2}Summary"

    caps = _detect_idea_capabilities(idea)
    extra_service = " + ".join(caps) if caps else f"{e2} Background Worker"
    phrases = _extract_feature_phrases(idea, max_items=4)
    label_core = " ".join(terms[:3]).title() if terms else "Custom"
    primary_req = _sanitize_label(phrases[0] if phrases else f"Manage {e2} workflows", 60)

    use_cases = [
        f"Manage {e2} & {e3}",
        *[p for p in phrases[:3]],
        f"Monitor {e4} & Status",
        f"Configure {e2} Settings",
    ]
    # Deduplicate keeping order
    dedup_uc: list[str] = []
    for uc in use_cases:
        if uc.lower() not in {x.lower() for x in dedup_uc}:
            dedup_uc.append(_sanitize_label(uc, 34))
    while len(dedup_uc) < 5:
        dedup_uc.append(f"Review {e5} Analytics" if len(dedup_uc) == 4 else f"Update {e3} Records")

    flow_steps = [
        f"User Opens {label_core}",
        f"Create / Input {e2}",
        f"Process {e3}",
        f"Store & Track {e4}",
        f"Trigger {caps[0]}" if caps else f"Validate {e2} Rules",
        f"View {e5} Output",
    ]

    return {
        "key": "custom",
        "label": f"{label_core} System",
        "entities": ("User", e2, e3, e4, e5),
        "backend": "FastAPI (Python) + SQLAlchemy 2.0",
        "frontend": "React + TypeScript + Vite",
        "database": "PostgreSQL (with Alembic migrations)",
        "extra_service": extra_service,
        "skills": [(f"{e2} Domain Modeling", 2, 4), ("FastAPI & Validation", 2, 4), ("React & TypeScript", 2, 4), ("Automated Testing", 1, 3)],
        "domain_req": primary_req,
        "actors": ("Primary User", "Operator / Admin"),
        "seq_action": f"Submit {e2} & {e3} request",
        "seq_service": f"{e2} Domain Service",
        "seq_ext": caps[0] if caps else f"{e4} Worker",
        "seq_ext_action": f"Execute {e3} processing",
        "use_cases": dedup_uc[:6],
        "flow_steps": flow_steps,
        "er_fields": [
            ("User", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "role", "")]),
            (e2, [("string", "id", "PK"), ("string", "owner_id", "FK"), ("string", "name", ""), ("string", "status", "")]),
            (e3, [("string", "id", "PK"), ("string", f"{e2.lower()}_id", "FK"), ("text", "payload", ""), ("datetime", "updated_at", "")]),
            (e4, [("string", "id", "PK"), ("string", f"{e3.lower()}_id", "FK"), ("string", "event_type", ""), ("datetime", "created_at", "")]),
            (e5, [("string", "id", "PK"), ("string", f"{e2.lower()}_id", "FK"), ("json", "metrics_json", "")]),
        ],
        "er_rels": [
            ("User", e2, "manages"),
            (e2, e3, "contains"),
            (e3, e4, "emits"),
            (e2, e5, "summarizes"),
        ],
        "class_spec": [
            ("User", ["+String id", "+String email", "+String role"], [f"+create{e2}()", f"+view{e5}()"]),
            (e2, ["+String id", "+String name", "+String status"], [f"+add{e3}()", "+updateStatus()"]),
            (e3, ["+String id", "+Text payload", "+DateTime updatedAt"], ["+validate()", f"+emit{e4}()"]),
            (e4, ["+String eventType", "+DateTime createdAt"], ["+record()"]),
            (e5, ["+JSON metricsJson"], ["+exportReport()"]),
        ],
        "class_rels": [
            ("User", e2, "1", "*", "owns"),
            (e2, e3, "1", "*", "tracks"),
            (e3, e4, "1", "*", "logs"),
            (e2, e5, "1", "*", "generates"),
        ],
    }


def _parse_preferred_stack(preferred_stack: str, domain: dict[str, Any]) -> tuple[str, str, str]:
    """Derive concrete (frontend, backend, database) labels honoring user preferred_stack."""
    fe = domain["frontend"]
    be = domain["backend"]
    db = domain["database"]
    raw = (preferred_stack or "").strip()
    if not raw:
        return fe, be, db

    low = raw.lower()
    if "next" in low:
        fe = "Next.js + TypeScript"
    elif "flutter" in low:
        fe = "Flutter (Mobile / Web)"
    elif "react native" in low:
        fe = "React Native"
    elif "vue" in low:
        fe = "Vue 3 + TypeScript"
    elif "angular" in low:
        fe = "Angular + TypeScript"
    elif "react" in low:
        fe = "React + TypeScript"

    if "spring" in low or "java" in low:
        be = "Spring Boot (Java)"
    elif "django" in low:
        be = "Django REST Framework"
    elif "flask" in low:
        be = "Flask (Python)"
    elif "express" in low or "node" in low or "nest" in low:
        be = "NestJS / Node.js API" if "nest" in low else "Node.js + Express"
    elif "go" in low or "gin" in low:
        be = "Go (Gin / Fiber API)"
    elif "fastapi" in low:
        be = "FastAPI (Python)"
    elif "supabase" in low:
        be = "Supabase Edge / REST API"
    elif "firebase" in low:
        be = "Firebase Cloud Functions"

    if "supabase" in low:
        db = "Supabase (PostgreSQL)"
    elif "firebase" in low or "firestore" in low:
        db = "Firebase Firestore"
    elif "mongo" in low:
        db = "MongoDB"
    elif "mysql" in low:
        db = "MySQL"
    elif "sqlite" in low:
        db = "SQLite"
    elif "postgres" in low:
        db = "PostgreSQL"

    return fe, be, db


def _build_diagrams(
    project_title: str,
    domain: dict[str, Any],
    short_idea: str,
    *,
    preferred_stack: str = "",
) -> dict[str, str]:
    safe_title = _sanitize_label(domain["label"], 32)
    extra = _sanitize_label(domain["extra_service"], 36)
    seq_svc = _sanitize_label(domain.get("seq_service", "Domain Service"), 28)
    seq_action = _sanitize_label(domain.get("seq_action", "Execute core workflow"), 36)
    seq_ext = _sanitize_label(domain.get("seq_ext", extra), 26)
    seq_ext_action = _sanitize_label(domain.get("seq_ext_action", "Process event & return result"), 36)
    actor_primary, actor_secondary = domain.get("actors", ("Primary User", "Admin / Operator"))
    actor_p = _sanitize_label(actor_primary, 24)
    actor_s = _sanitize_label(actor_secondary, 24)
    fe_label, be_label, db_label = _parse_preferred_stack(preferred_stack, domain)
    fe_short = _sanitize_label(fe_label.split("(")[0].strip(), 26)
    be_short = _sanitize_label(be_label.split("(")[0].strip(), 26)
    db_short = _sanitize_label(db_label.split("(")[0].strip(), 24)

    # 1. System Architecture — includes detected extra capabilities & preferred stack
    arch_lines = [
        "flowchart LR",
        f'    U(["{actor_p}"]) --> FE["{fe_short}"]',
        f'    A(["{actor_s}"]) --> FE',
        f'    FE --> API["{be_short}"]',
        '    API --> AUTH["Auth & RBAC"]',
        f'    API --> SVC["{seq_svc}"]',
        f'    SVC --> DB[("{db_short}")]',
        f'    SVC --> EXT["{extra}"]',
    ]
    for idx, cap in enumerate(_detect_idea_capabilities(short_idea)[:2], start=1):
        cap_clean = _sanitize_label(cap, 28)
        if cap_clean.lower() not in extra.lower():
            arch_lines.append(f'    SVC --> CAP{idx}["{cap_clean}"]')
    architecture = "\n".join(arch_lines)

    # 2. ER Database Schema — real domain entities, typed attributes & domain relationships
    er_lines = ["erDiagram"]
    for src, dst, rel_label in domain.get("er_rels", []):
        er_lines.append(f"    {src} ||--o{{ {dst} : {rel_label}")
    for ent_name, fields in domain.get("er_fields", []):
        er_lines.append(f"    {ent_name} {{")
        for ftype, fname, fkey in fields:
            suffix = f" {fkey}" if fkey else ""
            er_lines.append(f"        {ftype} {fname}{suffix}")
        er_lines.append("    }")
    er = "\n".join(er_lines)

    # 3. Domain Flow / Activity Lifecycle — real end-to-end flow for THIS project idea
    flow_steps = domain.get("flow_steps") or [
        "Define Scope",
        "Submit Input",
        "Validate & Process",
        "Persist Record",
        "Review Output",
    ]
    lc_lines = [
        "flowchart TD",
        f'    S(["Start: {_sanitize_label(project_title, 28)}"]) --> N1["1. {_sanitize_label(flow_steps[0], 34)}"]',
    ]
    for i in range(1, len(flow_steps)):
        lc_lines.append(f'    N{i} --> N{i + 1}["{i + 1}. {_sanitize_label(flow_steps[i], 34)}"]')
    lc_lines.append(f'    N{len(flow_steps)} --> E(["Done / Feedback"])')
    lifecycle = "\n".join(lc_lines)

    # 4. UML Sequence Diagram — real multi-participant workflow incl. external service
    sequence = "\n".join(
        [
            "sequenceDiagram",
            f"    actor User as {actor_p}",
            f"    participant UI as {fe_short}",
            f"    participant API as {be_short}",
            f"    participant SVC as {seq_svc}",
            f"    participant EXT as {seq_ext}",
            f"    participant DB as {db_short}",
            f"    User->>UI: {seq_action}",
            "    UI->>API: HTTPS Request + Bearer JWT",
            "    API->>SVC: Validate input & authorize role",
            f"    SVC->>EXT: {seq_ext_action}",
            "    EXT-->>SVC: Result / Confirmation",
            "    SVC->>DB: Transactional Insert / Update",
            "    DB-->>SVC: Persisted Record",
            "    SVC-->>API: Structured Response",
            "    API-->>UI: 200 OK JSON",
            "    UI-->>User: Updated Screen + Status",
        ]
    )

    # 5. UML Class Diagram — real domain attributes & methods
    cls_lines = ["classDiagram"]
    for cname, attrs, methods in domain.get("class_spec", []):
        cls_lines.append(f"    class {cname} {{")
        for attr in attrs:
            cls_lines.append(f"        {attr}")
        for meth in methods:
            cls_lines.append(f"        {meth}")
        cls_lines.append("    }")
    for src, dst, card1, card2, label in domain.get("class_rels", []):
        cls_lines.append(f'    {src} "{card1}" --> "{card2}" {dst} : {label}')
    class_diagram = "\n".join(cls_lines)

    # 6. UML Use Case Diagram — real actors & project-specific use cases
    ucs = domain.get("use_cases") or [domain["domain_req"]]
    uc_lines = [
        "flowchart LR",
        f'    ActorUser(["{actor_p}"])',
        f'    ActorAdmin(["{actor_s}"])',
        f'    subgraph SYS["{safe_title} Use Cases"]',
    ]
    for idx, label in enumerate(ucs[:6], start=1):
        uc_lines.append(f'        UC{idx}(["{_sanitize_label(label, 34)}"])')
    uc_lines.append("    end")
    split = min(4, len(ucs))
    for idx in range(1, split + 1):
        uc_lines.append(f"    ActorUser --> UC{idx}")
    for idx in range(max(1, len(ucs) - 2), len(ucs) + 1):
        uc_lines.append(f"    ActorAdmin --> UC{idx}")
    use_case = "\n".join(uc_lines)

    return {
        "architecture": architecture,
        "class_diagram": class_diagram,
        "use_case": use_case,
        "er_diagram": er,
        "sequence": sequence,
        "lifecycle": lifecycle,
    }


_SVG_CACHE_MAX = 64
_svg_cache: OrderedDict[str, dict[str, str]] = OrderedDict()
_svg_cache_lock = Lock()


def _sanitize_svg(svg: str) -> str:
    """Strip active script tags/embeds and inline event handlers while keeping Mermaid foreignObject labels."""
    cleaned = re.sub(r"<script\b[^>]*>.*?</script>", "", svg, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<(iframe|object|embed|applet)\b[^>]*>.*?</\1>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<(iframe|object|embed|applet|link)\b[^>]*/?>", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"javascript\s*:", "", cleaned, flags=re.IGNORECASE)
    return cleaned


def render_diagram_via_public_api(code: str) -> dict[str, str]:
    """Fetch rendered SVG from public diagram APIs (Kroki.io, then mermaid.ink).

    Caches only successful SVG responses so transient outages do not stick.
    """
    with _svg_cache_lock:
        cached = _svg_cache.get(code)
        if cached is not None:
            _svg_cache.move_to_end(code)
            return cached

    # 1. Kroki.io (POST raw Mermaid text -> SVG)
    try:
        resp = httpx.post(
            "https://kroki.io/mermaid/svg",
            content=code.encode("utf-8"),
            headers={"Content-Type": "text/plain", "User-Agent": "A-Z-Project-Assistant/1.0"},
            timeout=12.0,
        )
        if resp.status_code == 200 and "<svg" in resp.text:
            result = {"svg": _sanitize_svg(resp.text), "source": "kroki.io"}
            with _svg_cache_lock:
                _svg_cache[code] = result
                _svg_cache.move_to_end(code)
                while len(_svg_cache) > _SVG_CACHE_MAX:
                    _svg_cache.popitem(last=False)
            return result
    except Exception:
        pass

    # 2. mermaid.ink (GET base64url encoded Mermaid -> SVG)
    try:
        encoded = base64.urlsafe_b64encode(code.encode("utf-8")).decode("ascii")
        resp = httpx.get(
            f"https://mermaid.ink/svg/{encoded}",
            headers={"User-Agent": "A-Z-Project-Assistant/1.0"},
            timeout=12.0,
        )
        if resp.status_code == 200 and "<svg" in resp.text:
            result = {"svg": _sanitize_svg(resp.text), "source": "mermaid.ink"}
            with _svg_cache_lock:
                _svg_cache[code] = result
                _svg_cache.move_to_end(code)
                while len(_svg_cache) > _SVG_CACHE_MAX:
                    _svg_cache.popitem(last=False)
            return result
    except Exception:
        pass

    return {"svg": "", "source": "fallback_local"}


def _build_deterministic_blueprint(
    project: Project,
    idea: str,
    target_users: str,
    preferred_stack: str,
) -> dict[str, Any]:
    domain = _detect_domain(idea)
    fe_label, be_label, db_label = _parse_preferred_stack(preferred_stack, domain)
    short_idea = idea.strip().splitlines()[0][:120]
    summary = (
        f"{domain['label']} designed for {target_users or 'end users'}. "
        f"Addresses: {short_idea}."
    )

    stack = [
        {"layer": "Frontend", "choice": fe_label, "trade_off": "Fast iteration, strong typing, responsive UI; requires build step."},
        {"layer": "Backend API", "choice": be_label, "trade_off": "Clean OpenAPI docs, schema validation, great for modular services."},
        {"layer": "Database", "choice": db_label, "trade_off": "Reliable persistence and schema integrity; plan migrations early."},
        {"layer": "Integrations & Ops", "choice": domain["extra_service"], "trade_off": "Production readiness with clear separation of external dependencies."},
    ]

    requirements = [
        {"code": "REQ-001", "title": "Authentication & Role-Based Access", "description": "Users can register, sign in with JWT sessions, and access only authorized workspaces.", "priority": "high"},
        {"code": "REQ-002", "title": domain["domain_req"], "description": f"Core workflow implementing: {short_idea}", "priority": "critical"},
        {"code": "REQ-003", "title": "Structured Data Persistence & Validation", "description": "All inputs validated on backend before atomic commits to PostgreSQL.", "priority": "high"},
        {"code": "REQ-004", "title": "Search, Filtering & Status Tracking", "description": "Responsive dashboard with real-time search, filtering, and clear empty/error states.", "priority": "medium"},
        {"code": "REQ-005", "title": "Audit Logging & Observability", "description": "Track critical actions, errors, and deployment health checks.", "priority": "medium"},
    ]

    decisions = [
        {"code": "DEC-001", "title": "Layered REST Architecture", "chosen_option": f"{fe_label.split('(')[0].strip()} + {be_label.split('(')[0].strip()} + {db_label.split('(')[0].strip()}", "options_considered": ["Monolithic MVC", f"{fe_label.split('(')[0].strip()} + {be_label.split('(')[0].strip()} + {db_label.split('(')[0].strip()}", "Microservices"], "trade_offs": "Balances modularity and maintainability without microservices overhead."},
        {"code": "DEC-002", "title": "Database Migration Strategy", "chosen_option": f"{db_label.split('(')[0].strip()} with versioned migrations", "options_considered": ["Unversioned local DB", f"{db_label.split('(')[0].strip()} with versioned migrations"], "trade_offs": "Safe repeatable schema evolution across dev and production."},
        {"code": "DEC-003", "title": "Authentication Mechanism", "chosen_option": "JWT Bearer Auth + Hashed Passwords", "options_considered": ["Server Sessions", "JWT Bearer Auth + Hashed Passwords"], "trade_offs": "Stateless API scaling; requires secure secret management and expiry."},
    ]

    tasks = [
        {"code": "TSK-001", "title": "Initialize repository, env config & database schema", "phase": "foundation", "estimated_hours": 3.0},
        {"code": "TSK-002", "title": "Implement authentication, JWT & RBAC guards", "phase": "security", "estimated_hours": 4.0},
        {"code": "TSK-003", "title": f"Build core backend API for {domain['label']}", "phase": "backend", "estimated_hours": 6.0},
        {"code": "TSK-004", "title": "Build responsive frontend shell & main workflows", "phase": "frontend", "estimated_hours": 6.0},
        {"code": "TSK-005", "title": "Integrate search, filtering & error handling", "phase": "frontend", "estimated_hours": 3.0},
        {"code": "TSK-006", "title": "Write automated backend tests & frontend build checks", "phase": "testing", "estimated_hours": 4.0},
        {"code": "TSK-007", "title": "Dockerize app & configure cloud deployment + health checks", "phase": "deployment", "estimated_hours": 3.0},
    ]

    skills = [
        {"name": name, "category": "technical", "current_level": cur, "target_level": tgt}
        for name, cur, tgt in domain["skills"]
    ]

    test_cases = [
        {"code": "TST-001", "req_code": "REQ-001", "title": "Verify register, login, and unauthorized access returns 401/403"},
        {"code": "TST-002", "req_code": "REQ-002", "title": "Verify core end-to-end CRUD workflow persists across reload"},
        {"code": "TST-003", "req_code": "REQ-003", "title": "Verify invalid payloads return 422 and duplicate keys return 409"},
    ]

    risks = [
        {"risk": "Scope creep during implementation", "mitigation": "Freeze MVP requirements (REQ-001..REQ-003) before adding stretch features."},
        {"risk": "Database schema drift between local & prod", "mitigation": "Run Alembic migrations in deployment pipeline and avoid ephemeral SQLite in prod."},
        {"risk": "Untested edge cases / deployment failures", "mitigation": "Run pytest + frontend build in GitHub Actions CI before deploying."},
    ]

    return {
        "provider": "blueprint_engine",
        "title": project.title,
        "domain_label": domain["label"],
        "summary": summary,
        "tech_stack": stack,
        "requirements": requirements,
        "decisions": decisions,
        "tasks": tasks,
        "skills": skills,
        "test_cases": test_cases,
        "risks": risks,
        "diagrams": _build_diagrams(project.title, domain, short_idea, preferred_stack=preferred_stack),
    }


def _looks_like_valid_mermaid(code: Any, expected_prefixes: tuple[str, ...]) -> bool:
    if not isinstance(code, str):
        return False
    stripped = code.strip()
    if len(stripped) < 20:
        return False
    return any(stripped.startswith(p) for p in expected_prefixes)


def _try_llm_blueprint(
    project: Project,
    idea: str,
    target_users: str,
    preferred_stack: str,
    fallback: dict[str, Any],
) -> dict[str, Any] | None:
    prompt = (
        "Generate a concise JSON software project blueprint tailored strictly to this idea, with keys: "
        "summary (string), domain_label (string), "
        "tech_stack (list of {layer, choice, trade_off}), "
        "requirements (list of {code, title, description, priority}), "
        "decisions (list of {code, title, chosen_option, options_considered, trade_offs}), "
        "tasks (list of {code, title, phase, estimated_hours}), "
        "skills (list of {name, category, current_level, target_level}), "
        "test_cases (list of {code, req_code, title}), "
        "risks (list of {risk, mitigation}), "
        "diagrams (object with valid Mermaid source strings for keys: "
        "architecture (flowchart LR), class_diagram (classDiagram), use_case (flowchart LR), "
        "er_diagram (erDiagram), sequence (sequenceDiagram), lifecycle (flowchart TD) — "
        "all using domain-specific entities, attributes, actors, and workflow steps for this exact idea). "
        "Return ONLY valid JSON without markdown fences.\n"
        f"Project: {project.title}\nIdea: {idea}\n"
        f"Target Users: {target_users or 'General users'}\n"
        f"Preferred Stack: {preferred_stack or 'Best fit'}"
    )

    raw_text: str | None = None
    provider = ""

    if settings.gemini_api_key:
        try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.gemini_model}:generateContent"
            )
            resp = httpx.post(
                url,
                params={"key": settings.gemini_api_key},
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=30.0,
            )
            resp.raise_for_status()
            raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            provider = "gemini"
        except Exception:
            raw_text = None

    if raw_text is None and settings.openai_api_key:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=30.0,
            )
            resp.raise_for_status()
            raw_text = resp.json()["choices"][0]["message"]["content"]
            provider = "openai"
        except Exception:
            raw_text = None

    if not raw_text:
        return None

    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    try:
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict) or not parsed.get("requirements"):
            return None
        merged = dict(fallback)
        for key in ("summary", "domain_label", "tech_stack", "requirements", "decisions", "tasks", "skills", "test_cases", "risks"):
            if parsed.get(key):
                merged[key] = parsed[key]
        raw_diagrams = parsed.get("diagrams")
        if isinstance(raw_diagrams, dict):
            valid_prefixes = {
                "architecture": ("flowchart", "graph"),
                "class_diagram": ("classDiagram",),
                "use_case": ("flowchart", "graph"),
                "er_diagram": ("erDiagram",),
                "sequence": ("sequenceDiagram",),
                "lifecycle": ("flowchart", "graph"),
            }
            merged_diagrams = dict(fallback["diagrams"])
            for dk, prefixes in valid_prefixes.items():
                if _looks_like_valid_mermaid(raw_diagrams.get(dk), prefixes):
                    merged_diagrams[dk] = raw_diagrams[dk].strip()
            merged["diagrams"] = merged_diagrams
        merged["provider"] = provider
        return merged
    except Exception:
        return None


def generate_project_blueprint(
    project: Project,
    idea: str,
    target_users: str = "",
    preferred_stack: str = "",
) -> dict[str, Any]:
    """Generate a complete project context blueprint including 6 UML & architecture diagrams."""
    fallback = _build_deterministic_blueprint(project, idea, target_users, preferred_stack)
    if settings.gemini_api_key or settings.openai_api_key:
        llm_result = _try_llm_blueprint(project, idea, target_users, preferred_stack, fallback)
        if llm_result is not None:
            return llm_result
    return fallback


def _safe_float(value: Any, default: float = 3.0) -> float:
    try:
        return max(float(value), 0.5)
    except (TypeError, ValueError):
        return default


def _safe_int_level(value: Any, default: int = 2) -> int:
    try:
        return min(max(int(value), 1), 5)
    except (TypeError, ValueError):
        return default


def stage_blueprint_proposals(
    db: Session,
    project: Project,
    user: User,
    blueprint: dict[str, Any],
) -> dict[str, int]:
    """Stage Requirements, Decisions, Tasks, Skills, and Blueprint Artifact as pending Proposals."""
    if not isinstance(blueprint, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Blueprint payload must be a JSON object.",
        )

    existing_req_codes = {r.code.upper() for r in db.scalars(select(Requirement).where(Requirement.project_id == project.id)).all()}
    existing_dec_codes = {d.code.upper() for d in db.scalars(select(Decision).where(Decision.project_id == project.id)).all()}
    existing_task_codes = {t.code.upper() for t in db.scalars(select(Task).where(Task.project_id == project.id)).all()}
    existing_skills = {s.name.strip().lower() for s in db.scalars(select(Skill).where(Skill.project_id == project.id)).all()}
    blueprint_artifact_title = f"Architecture & Context Blueprint — {project.title}"[:200]
    existing_artifact_titles = {
        a.title.strip().lower()
        for a in db.scalars(select(Artifact).where(Artifact.project_id == project.id)).all()
    }

    pending = db.scalars(select(Proposal).where(Proposal.project_id == project.id, Proposal.status == ProposalStatus.PENDING)).all()
    for p in pending:
        code = str((p.payload_json or {}).get("code", "")).upper()
        if p.target_entity_type == TargetEntityType.REQUIREMENT and code:
            existing_req_codes.add(code)
        elif p.target_entity_type == TargetEntityType.DECISION and code:
            existing_dec_codes.add(code)
        elif p.target_entity_type == TargetEntityType.TASK and code:
            existing_task_codes.add(code)
        elif p.target_entity_type == TargetEntityType.SKILL:
            existing_skills.add(str((p.payload_json or {}).get("name", "")).strip().lower())
        elif p.target_entity_type == TargetEntityType.ARTIFACT:
            existing_artifact_titles.add(str((p.payload_json or {}).get("title", "")).strip().lower())

    counts = {"requirements": 0, "decisions": 0, "tasks": 0, "skills": 0, "artifacts": 0}

    reqs_raw = blueprint.get("requirements", [])
    for r in reqs_raw if isinstance(reqs_raw, list) else []:
        if not isinstance(r, dict):
            continue
        code = str(r.get("code", "")).strip().upper()[:32]
        title = str(r.get("title", "")).strip()[:200]
        if len(code) < 2 or len(title) < 2 or code in existing_req_codes:
            continue
        existing_req_codes.add(code)
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.REQUIREMENT,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "code": code,
                    "title": title,
                    "description": str(r.get("description", "")),
                    "priority": r.get("priority", "medium")
                    if r.get("priority") in ("low", "medium", "high", "critical")
                    else "medium",
                },
                rationale="Generated by Idea Blueprint Engine",
                status=ProposalStatus.PENDING,
            )
        )
        counts["requirements"] += 1

    decs_raw = blueprint.get("decisions", [])
    for d in decs_raw if isinstance(decs_raw, list) else []:
        if not isinstance(d, dict):
            continue
        code = str(d.get("code", "")).strip().upper()[:32]
        title = str(d.get("title", "")).strip()[:200]
        if len(code) < 2 or len(title) < 2 or code in existing_dec_codes:
            continue
        existing_dec_codes.add(code)
        opts = d.get("options_considered", [])
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.DECISION,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "code": code,
                    "title": title,
                    "chosen_option": str(d.get("chosen_option", ""))[:200],
                    "options_considered": [str(o) for o in opts] if isinstance(opts, list) else [],
                    "trade_offs": str(d.get("trade_offs", "")),
                },
                rationale="Generated by Idea Blueprint Engine",
                status=ProposalStatus.PENDING,
            )
        )
        counts["decisions"] += 1

    tasks_raw = blueprint.get("tasks", [])
    for t in tasks_raw if isinstance(tasks_raw, list) else []:
        if not isinstance(t, dict):
            continue
        code = str(t.get("code", "")).strip().upper()[:32]
        title = str(t.get("title", "")).strip()[:200]
        if len(code) < 2 or len(title) < 2 or code in existing_task_codes:
            continue
        existing_task_codes.add(code)
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.TASK,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "code": code,
                    "title": title,
                    "phase": str(t.get("phase", "implementation"))[:64],
                    "estimated_hours": _safe_float(t.get("estimated_hours", 3.0)),
                },
                rationale="Generated by Idea Blueprint Engine",
                status=ProposalStatus.PENDING,
            )
        )
        counts["tasks"] += 1

    skills_raw = blueprint.get("skills", [])
    for s in skills_raw if isinstance(skills_raw, list) else []:
        if not isinstance(s, dict):
            continue
        name = str(s.get("name", "")).strip()[:120]
        if not name or name.lower() in existing_skills:
            continue
        existing_skills.add(name.lower())
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.SKILL,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "name": name,
                    "category": str(s.get("category", "technical"))[:80],
                    "current_level": _safe_int_level(s.get("current_level", 2), 2),
                    "target_level": _safe_int_level(s.get("target_level", 4), 4),
                },
                rationale="Generated by Idea Blueprint Engine",
                status=ProposalStatus.PENDING,
            )
        )
        counts["skills"] += 1

    if blueprint_artifact_title.lower() not in existing_artifact_titles:
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.ARTIFACT,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "title": blueprint_artifact_title,
                    "artifact_type": ArtifactType.DIAGRAM.value,
                    "uri_or_path": "blueprint://mermaid-diagrams",
                    "summary": str(blueprint.get("summary", ""))[:1000],
                },
                rationale="Full project blueprint & Mermaid diagrams artifact",
                status=ProposalStatus.PENDING,
            )
        )
        counts["artifacts"] = 1

    if sum(counts.values()) > 0:
        record_audit_event(
            db,
            project_id=project.id,
            actor_user_id=user.id,
            actor_type=ActorType.SYSTEM,
            entity_type="blueprint",
            entity_id=project.id,
            action="blueprint_proposals_staged",
            after_state=counts,
        )
        db.commit()
    return counts


def save_project_blueprint(
    db: Session,
    project: Project,
    idea: str,
    target_users: str,
    preferred_stack: str,
    blueprint: dict[str, Any],
) -> ProjectBlueprint:
    """Persist the latest generated blueprint for a project so work never disappears."""
    record = db.scalar(
        select(ProjectBlueprint).where(ProjectBlueprint.project_id == project.id)
    )
    if record is None:
        record = ProjectBlueprint(
            project_id=project.id,
            idea=idea,
            target_users=target_users,
            preferred_stack=preferred_stack,
            blueprint_json=blueprint,
        )
        db.add(record)
    else:
        record.idea = idea
        record.target_users = target_users
        record.preferred_stack = preferred_stack
        record.blueprint_json = blueprint
    db.commit()
    db.refresh(record)
    return record


def get_latest_blueprint(db: Session, project_id: str) -> ProjectBlueprint | None:
    return db.scalar(
        select(ProjectBlueprint).where(ProjectBlueprint.project_id == project_id)
    )


def stage_blueprint_test_cases(
    db: Session,
    project: Project,
    user: User,
    blueprint: dict[str, Any],
) -> dict[str, Any]:
    """Stage Blueprint test_cases as pending Proposals linked to real accepted REQ UUIDs."""
    reqs = db.scalars(
        select(Requirement).where(
            Requirement.project_id == project.id,
            Requirement.approval_state == ApprovalState.ACCEPTED,
        )
    ).all()
    req_by_code = {r.code.upper(): r for r in reqs}
    if not req_by_code:
        return {
            "staged": 0,
            "skipped_missing_req": len(blueprint.get("test_cases", []) or []),
            "message": "Approve your Requirement (REQ-*) proposals first so test cases can link to them.",
        }

    existing_tc_codes = {
        tc.code.upper()
        for tc in db.scalars(select(TestCase).where(TestCase.project_id == project.id)).all()
    }
    pending = db.scalars(
        select(Proposal).where(
            Proposal.project_id == project.id,
            Proposal.status == ProposalStatus.PENDING,
            Proposal.target_entity_type == TargetEntityType.TEST_CASE,
        )
    ).all()
    for p in pending:
        code = str((p.payload_json or {}).get("code", "")).upper()
        if code:
            existing_tc_codes.add(code)

    staged = 0
    skipped = 0
    raw_tcs = blueprint.get("test_cases", [])
    for tc in raw_tcs if isinstance(raw_tcs, list) else []:
        if not isinstance(tc, dict):
            continue
        code = str(tc.get("code", "")).strip().upper()[:32]
        req_code = str(tc.get("req_code", "")).strip().upper()
        title = str(tc.get("title", "")).strip()[:200]
        req = req_by_code.get(req_code)
        if req is None:
            skipped += 1
            continue
        if not code or not title or code in existing_tc_codes:
            continue
        existing_tc_codes.add(code)
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.TEST_CASE,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "requirement_id": req.id,
                    "code": code,
                    "title": title,
                    "execution_status": TestExecutionStatus.DRAFT.value,
                },
                rationale=f"Blueprint test case mapped to {req.code}",
                status=ProposalStatus.PENDING,
            )
        )
        staged += 1

    if staged > 0:
        record_audit_event(
            db,
            project_id=project.id,
            actor_user_id=user.id,
            actor_type=ActorType.SYSTEM,
            entity_type="blueprint",
            entity_id=project.id,
            action="blueprint_tests_staged",
            after_state={"staged": staged, "skipped_missing_req": skipped},
        )
        db.commit()

    return {
        "staged": staged,
        "skipped_missing_req": skipped,
        "message": (
            f"Staged {staged} test case proposal(s) linked to your accepted requirements."
            if staged > 0
            else "All matching blueprint test cases are already created or pending review."
        ),
    }


_PHASE_ORDER = {
    "foundation": 0,
    "setup": 0,
    "security": 1,
    "auth": 1,
    "backend": 2,
    "api": 2,
    "database": 2,
    "frontend": 3,
    "ui": 3,
    "implementation": 3,
    "testing": 4,
    "qa": 4,
    "validation": 4,
    "deployment": 5,
    "docs": 5,
}


def stage_sequential_dependencies(
    db: Session,
    project: Project,
    user: User,
) -> dict[str, Any]:
    """Stage acyclic sequential task dependencies ordered by SDLC phase and task code."""
    tasks = list(
        db.scalars(
            select(Task).where(
                Task.project_id == project.id,
                Task.approval_state == ApprovalState.ACCEPTED,
            )
        ).all()
    )
    if len(tasks) < 2:
        return {
            "staged": 0,
            "message": "Add or approve at least 2 tasks before linking sequential phases.",
        }

    ordered = sorted(
        tasks,
        key=lambda t: (_PHASE_ORDER.get(t.phase.lower(), 3), t.code.upper()),
    )
    existing_edges = {
        (d.predecessor_task_id, d.successor_task_id)
        for d in db.scalars(
            select(Dependency).where(
                Dependency.project_id == project.id,
                Dependency.approval_state == ApprovalState.ACCEPTED,
            )
        ).all()
    }
    pending = db.scalars(
        select(Proposal).where(
            Proposal.project_id == project.id,
            Proposal.status == ProposalStatus.PENDING,
            Proposal.target_entity_type == TargetEntityType.DEPENDENCY,
        )
    ).all()
    for p in pending:
        pj = p.payload_json or {}
        if pj.get("predecessor_task_id") and pj.get("successor_task_id"):
            existing_edges.add((str(pj["predecessor_task_id"]), str(pj["successor_task_id"])))

    staged = 0
    for idx in range(len(ordered) - 1):
        pred = ordered[idx]
        succ = ordered[idx + 1]
        if (pred.id, succ.id) in existing_edges or (succ.id, pred.id) in existing_edges:
            continue
        existing_edges.add((pred.id, succ.id))
        db.add(
            Proposal(
                project_id=project.id,
                created_by_user_id=user.id,
                proposer_type=ProposerType.ASSISTANT,
                target_entity_type=TargetEntityType.DEPENDENCY,
                operation=ProposalOperation.CREATE,
                payload_json={
                    "predecessor_task_id": pred.id,
                    "successor_task_id": succ.id,
                },
                rationale=f"Suggested SDLC sequence: {pred.code} ({pred.phase}) → {succ.code} ({succ.phase})",
                status=ProposalStatus.PENDING,
            )
        )
        staged += 1

    if staged > 0:
        record_audit_event(
            db,
            project_id=project.id,
            actor_user_id=user.id,
            actor_type=ActorType.SYSTEM,
            entity_type="dependency",
            entity_id=project.id,
            action="blueprint_dependencies_staged",
            after_state={"staged": staged},
        )
        db.commit()

    return {
        "staged": staged,
        "message": (
            f"Staged {staged} sequential phase dependency proposal(s) ({ordered[0].code} → ... → {ordered[-1].code})."
            if staged > 0
            else "All sequential task dependencies are already linked or pending review."
        ),
    }
