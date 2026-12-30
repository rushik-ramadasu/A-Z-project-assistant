import base64
from collections import OrderedDict
import json
import re
from threading import Lock
from typing import Any
import zlib

from fastapi import HTTPException, status
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.context import Artifact, Decision, Dependency, Requirement, Skill, Task, TestCase
from app.models.github_sdlc import GitHubRepository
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


BLUEPRINT_SCHEMA_VERSION = 3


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
    if _has_any_keyword(lowered, ("movie", "cinema", "theater", "theatre", "seat", "hotel", "flight", "travel", "parking", "airline")) and not _has_any_keyword(lowered, ("doctor", "patient", "hospital", "clinic", "medical", "prescription")):
        if _has_any_keyword(lowered, ("flight", "airline", "airport")):
            ent_place, ent_slot, ent_res, ent_book = "Airport", "FlightSchedule", "SeatLock", "FlightTicket"
            b_label = "Flight & Travel Booking Platform"
            b_actor_s = "Airline Ops"
            b_ucs = ["Search Routes & Fares", "Select Cabin Seat Map", "Hold Fare with TTL Lock", "Pay & Issue E-Ticket", "Manage Flight Schedules", "Check Boarding Pass"]
            b_steps = ["Search Origin & Dates", "Pick Seat on Cabin Map", "Hold Fare (Redis TTL)", "Complete Payment", "Generate PNR & Boarding Pass", "Verify Check-In Gate"]
        elif _has_any_keyword(lowered, ("hotel", "hostel", "room", "resort", "stay")):
            ent_place, ent_slot, ent_res, ent_book = "Property", "RoomCategory", "RoomHold", "StayBooking"
            b_label = "Hotel & Stay Reservation Platform"
            b_actor_s = "Host / Hotelier"
            b_ucs = ["Search Stays & Amenities", "Inspect Room Availability", "Hold Room Dates with TTL", "Pay & Receive Voucher", "Manage Rates & Inventory", "Check-In Guest QR"]
            b_steps = ["Search Destination & Dates", "Select Room Category", "Hold Inventory (Redis TTL)", "Confirm Payment", "Issue Booking Voucher", "Guest Check-In"]
        elif _has_any_keyword(lowered, ("parking", "garage", "valet", "ev")):
            ent_place, ent_slot, ent_res, ent_book = "ParkingLot", "ParkingZone", "BayLock", "ParkingPass"
            b_label = "Smart Parking Reservation Platform"
            b_actor_s = "Lot Operator"
            b_ucs = ["Find Nearby Lots", "Inspect Live Bay Availability", "Reserve Bay with Timer", "Pay & Issue Gate QR", "Manage Dynamic Tariffs", "Scan Gate Entry & Exit"]
            b_steps = ["Locate Parking Lot", "Pick Available Bay", "Hold Bay (Redis TTL)", "Pay Pass Fee", "Generate Entry QR", "Scan Out & Settle"]
        else:
            ent_place, ent_slot, ent_res, ent_book = "Venue", "ShowSchedule", "SeatReservation", "TicketBooking"
            b_label = "Booking & Seat Reservation Platform"
            b_actor_s = "Venue Admin"
            b_ucs = ["Browse Venues & Shows", "Inspect Live Seat Map", "Lock Seat with TTL Timer", "Pay & Receive E-Ticket", "Manage Pricing & Schedules", "Verify Ticket at Entry"]
            b_steps = ["Search Venue & Show", "View Live Seat Map", "Hold Seat (Redis TTL)", "Complete Payment", "Generate QR E-Ticket", "Scan Ticket at Gate"]
        return {
            "key": "booking_travel",
            "label": b_label,
            "entities": ("Customer", ent_place, ent_slot, ent_res, ent_book),
            "backend": "FastAPI (Python) with atomic reservation locking",
            "frontend": "React + TypeScript (interactive selector & checkout)",
            "database": "PostgreSQL + Redis TTL Locks",
            "extra_service": "Distributed Lock Cache + Payment Gateway",
            "skills": [("Transactional Locking", 1, 4), ("React Interactive UI", 2, 4), ("Payment Integration", 1, 3), ("Dynamic Pricing Logic", 1, 3)],
            "domain_req": "Live availability map, temporary lock, payment, and e-ticket confirmation",
            "actors": ("Customer", b_actor_s),
            "seq_action": f"Select {ent_slot} & lock {ent_res}",
            "seq_service": "Reservation & Lock Service",
            "seq_ext": "Payment Gateway",
            "seq_ext_action": "Authorize payment & confirm PNR",
            "use_cases": b_ucs,
            "flow_steps": b_steps,
            "er_fields": [
                ("Customer", [("string", "id", "PK"), ("string", "email", "UK"), ("string", "phone", "")]),
                (ent_place, [("string", "id", "PK"), ("string", "name", ""), ("string", "city", ""), ("int", "capacity", "")]),
                (ent_slot, [("string", "id", "PK"), ("string", "place_id", "FK"), ("datetime", "start_time", ""), ("float", "base_price", "")]),
                (ent_res, [("string", "id", "PK"), ("string", "slot_id", "FK"), ("string", "unit_code", ""), ("datetime", "lock_expires_at", "")]),
                (ent_book, [("string", "id", "PK"), ("string", "pnr_code", "UK"), ("float", "amount_paid", ""), ("string", "status", "")]),
            ],
            "er_rels": [
                (ent_place, ent_slot, "hosts"),
                (ent_slot, ent_res, "locks"),
                ("Customer", ent_book, "places"),
                (ent_book, ent_res, "confirms"),
            ],
            "class_spec": [
                ("Customer", ["+String id", "+String email", "+String phone"], ["+browseOptions()", "+confirmBooking()"]),
                (ent_place, ["+String id", "+String name", "+int capacity"], ["+getLayout()", "+updateCapacity()"]),
                (ent_slot, ["+String id", "+DateTime startTime", "+float basePrice"], ["+getAvailableUnits()", "+calcPrice()"]),
                (ent_res, ["+String unitCode", "+DateTime lockExpiresAt"], ["+acquireLock()", "+releaseLock()"]),
                (ent_book, ["+String pnrCode", "+float amountPaid", "+String status"], ["+confirmPayment()", "+issueETicket()"]),
            ],
            "class_rels": [
                (ent_place, ent_slot, "1", "*", "schedules"),
                (ent_slot, ent_res, "1", "*", "tracks"),
                ("Customer", ent_book, "1", "*", "creates"),
                (ent_book, ent_res, "1", "*", "includes"),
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
    if _has_any_keyword(lowered, ("event", "campus", "qr", "attendance", "club", "registration", "ticket", "conference")) and not _has_any_keyword(lowered, ("hr", "employee", "payroll", "leave")):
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
    if _has_any_keyword(lowered, ("hr", "employee", "payroll", "leave", "workforce", "staff", "recruitment", "hiring")):
        return {
            "key": "hr_workplace",
            "label": "Workforce & HR Operations Platform",
            "entities": ("Employee", "Department", "LeaveRequest", "ShiftLog", "PayrollSlip"),
            "backend": "FastAPI (Python) with Role-Based Approvals",
            "frontend": "React + TypeScript (self-service & HR console)",
            "database": "PostgreSQL (org chart, leaves & payroll audit)",
            "extra_service": "Approval Workflow Engine + PDF Payslip Exporter",
            "skills": [("RBAC & Approvals", 2, 4), ("FastAPI Validation", 2, 4), ("PostgreSQL Audit Logs", 2, 4), ("PDF Report Generation", 1, 3)],
            "domain_req": "Employee directory, leave approvals, attendance tracking, and payroll runs",
            "actors": ("Employee", "HR Manager"),
            "seq_action": "Submit leave or timesheet request",
            "seq_service": "HR Approval & Payroll Service",
            "seq_ext": "Notification & Payslip Worker",
            "seq_ext_action": "Notify manager & update balance",
            "use_cases": ["Manage Employee Directory", "Submit Leave Request", "Approve Team Timesheets", "Generate Monthly Payslips", "Track Department Headcount", "Export Compliance Reports"],
            "flow_steps": ["Employee Logs Request", "Check Leave / Policy Quota", "Notify Department Manager", "Record Approval Decision", "Sync Payroll Ledger", "Export Monthly Slip"],
            "er_fields": [
                ("Department", [("string", "id", "PK"), ("string", "name", "UK"), ("string", "cost_center", "")]),
                ("Employee", [("string", "id", "PK"), ("string", "department_id", "FK"), ("string", "email", "UK"), ("string", "role", "")]),
                ("LeaveRequest", [("string", "id", "PK"), ("string", "employee_id", "FK"), ("date", "start_date", ""), ("string", "status", "")]),
                ("ShiftLog", [("string", "id", "PK"), ("string", "employee_id", "FK"), ("datetime", "clock_in", ""), ("float", "hours_worked", "")]),
                ("PayrollSlip", [("string", "id", "PK"), ("string", "employee_id", "FK"), ("string", "month", ""), ("decimal", "net_pay", "")]),
            ],
            "er_rels": [
                ("Department", "Employee", "contains"),
                ("Employee", "LeaveRequest", "submits"),
                ("Employee", "ShiftLog", "records"),
                ("Employee", "PayrollSlip", "receives"),
            ],
            "class_spec": [
                ("Department", ["+String name", "+String costCenter"], ["+listMembers()"]),
                ("Employee", ["+String id", "+String email", "+String role"], ["+applyLeave()", "+clockIn()"]),
                ("LeaveRequest", ["+Date startDate", "+String status"], ["+approve()", "+reject()"]),
                ("PayrollSlip", ["+String month", "+Decimal netPay"], ["+calculatePay()", "+exportPdf()"]),
            ],
            "class_rels": [
                ("Department", "Employee", "1", "*", "employs"),
                ("Employee", "LeaveRequest", "1", "*", "requests"),
                ("Employee", "PayrollSlip", "1", "*", "earns"),
            ],
        }
    if _has_any_keyword(lowered, ("inventory", "library", "book", "asset", "warehouse", "stock", "supplier", "sku")):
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


def _parse_actors(target_users: str, default_actors: tuple[str, str]) -> tuple[str, str]:
    """Extract 1-2 human-readable actors from target_users when provided."""
    raw = (target_users or "").strip()
    if not raw:
        return default_actors
    parts = [p.strip() for p in re.split(r",|/|&|\band\b", raw, flags=re.IGNORECASE) if p.strip()]
    primary = _sanitize_label(parts[0], 24) if len(parts) >= 1 else default_actors[0]
    secondary = _sanitize_label(parts[1], 24) if len(parts) >= 2 else default_actors[1]
    if primary.lower() == secondary.lower():
        secondary = default_actors[1]
    return primary or default_actors[0], secondary or default_actors[1]


def _snake_rel(label: str, fallback: str = "links") -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", (label or "").lower()).strip("_")
    if not clean or not clean[0].isalpha():
        return fallback
    return clean[:28]


def _personalize_domain_with_idea(
    domain: dict[str, Any],
    project_title: str,
    idea: str,
    target_users: str,
    context_hints: str = "",
) -> dict[str, Any]:
    """Weave project-specific nouns, actors, endpoints, and features into domain metadata
    so even two projects within the same broad category get genuinely distinct UML diagrams.
    """
    personalized = dict(domain)
    personalized["er_fields"] = [(e, list(f)) for e, f in domain.get("er_fields", [])]
    personalized["er_rels"] = list(domain.get("er_rels", []))
    personalized["class_spec"] = [(c, list(a), list(m)) for c, a, m in domain.get("class_spec", [])]
    personalized["class_rels"] = list(domain.get("class_rels", []))
    personalized["use_cases"] = list(domain.get("use_cases", []))
    personalized["flow_steps"] = list(domain.get("flow_steps", []))

    actor_p, actor_s = _parse_actors(target_users, domain.get("actors", ("Primary User", "Admin / Operator")))
    personalized["actors"] = (actor_p, actor_s)

    combined_text = " ".join(x for x in (idea, context_hints, project_title) if x).strip()
    existing_ent_words = {
        w.lower()
        for ent in domain.get("entities", ())
        for w in re.findall(r"[A-Za-z][a-z]+|[A-Z]+", ent)
    }
    generic_domain_words = {
        "ai", "ml", "llm", "nlp", "rag", "health", "healthcare", "medical", "ecommerce",
        "commerce", "shop", "store", "fintech", "finance", "edtech", "learning", "iot",
        "booking", "reservation", "fitness", "workout", "delivery", "social", "campus",
        "event", "events", "hr", "inventory", "tracker", "tracking", "portal", "hub",
        "pro", "smart", "auto", "automated", "assistant", "prediction", "analytics",
        "management", "github", "imported", "directly", "https", "http", "com",
    } | existing_ent_words

    raw_terms = _extract_idea_terms(combined_text, max_terms=14)
    specific_terms = [t for t in raw_terms if t.lower() not in generic_domain_words]
    if not specific_terms:
        specific_terms = [t for t in _extract_idea_terms(project_title, max_terms=6) if t.lower() not in existing_ent_words]

    spec_e1 = _safe_ident(specific_terms[0], "") if len(specific_terms) >= 1 else ""
    spec_e2 = _safe_ident(specific_terms[1], "") if len(specific_terms) >= 2 else ""
    if spec_e2 and spec_e2 == spec_e1:
        spec_e2 = ""

    existing_er_names = {name.lower() for name, _ in personalized["er_fields"]}
    existing_cls_names = {name.lower() for name, _, _ in personalized["class_spec"]}

    # Avoid adding an idea entity in "custom" if it already formed the core tables
    if domain.get("key") != "custom":
        anchor_ent = personalized["er_fields"][0][0] if personalized["er_fields"] else "User"
        target_ent = personalized["er_fields"][-1][0] if len(personalized["er_fields"]) > 1 else anchor_ent
        if spec_e1 and spec_e1.lower() not in existing_er_names:
            fk_name = f"{anchor_ent.lower()}_id"
            second_attr = _snake_rel(specific_terms[1], "payload") if len(specific_terms) > 1 else "title"
            if second_attr in ("id", fk_name, "status"):
                second_attr = "detail"
            personalized["er_fields"].append(
                (
                    spec_e1,
                    [
                        ("string", "id", "PK"),
                        ("string", fk_name, "FK"),
                        ("string", second_attr, ""),
                        ("string", "status", ""),
                        ("datetime", "updated_at", ""),
                    ],
                )
            )
            personalized["er_rels"].append((anchor_ent, spec_e1, _snake_rel(f"manages_{spec_e1}", "manages")))
            if target_ent != anchor_ent:
                personalized["er_rels"].append((spec_e1, target_ent, _snake_rel(f"produces_{target_ent}", "produces")))
            existing_er_names.add(spec_e1.lower())

        if spec_e2 and spec_e2.lower() not in existing_er_names and len(personalized["er_fields"]) < 7:
            parent_ent = spec_e1 if spec_e1 else anchor_ent
            personalized["er_fields"].append(
                (
                    spec_e2,
                    [
                        ("string", "id", "PK"),
                        ("string", f"{parent_ent.lower()}_id", "FK"),
                        ("string", "metric_key", ""),
                        ("float", "score", ""),
                    ],
                )
            )
            personalized["er_rels"].append((parent_ent, spec_e2, _snake_rel(f"tracks_{spec_e2}", "tracks")))

        cls_anchor = personalized["class_spec"][0][0] if personalized["class_spec"] else "User"
        if spec_e1 and spec_e1.lower() not in existing_cls_names:
            attr_name = specific_terms[1].lower() if len(specific_terms) > 1 else "summary"
            attr_name = re.sub(r"[^a-z0-9_]", "", attr_name) or "summary"
            meth1 = f"+process{spec_e1}()"
            meth2 = f"+validate{spec_e2 or 'Rules'}()"
            personalized["class_spec"].append(
                (
                    spec_e1,
                    ["+String id", f"+String {attr_name}", "+String status"],
                    [meth1, meth2],
                )
            )
            personalized["class_rels"].append((cls_anchor, spec_e1, "1", "*", f"handles {spec_e1}"))
            existing_cls_names.add(spec_e1.lower())

        if spec_e2 and spec_e2.lower() not in existing_cls_names and len(personalized["class_spec"]) < 7:
            parent_cls = spec_e1 if spec_e1 and spec_e1.lower() in existing_cls_names else cls_anchor
            personalized["class_spec"].append(
                (
                    spec_e2,
                    ["+String id", "+float score", "+DateTime evaluatedAt"],
                    [f"+compute{spec_e2}()"],
                )
            )
            personalized["class_rels"].append((parent_cls, spec_e2, "1", "*", f"produces {spec_e2}"))

    phrases = _extract_feature_phrases(idea, max_items=4)
    caps = _detect_idea_capabilities(combined_text)

    # Blend extracted prompt phrases ahead of generic domain use cases
    merged_ucs: list[str] = []
    candidate_ucs = (
        ([f"Manage {spec_e1} Workflows"] if spec_e1 else [])
        + phrases
        + ([f"Inspect {spec_e2} Insights"] if spec_e2 else [])
        + personalized["use_cases"]
    )
    for uc in candidate_ucs:
        clean_uc = _sanitize_label(uc, 34)
        if clean_uc and clean_uc.lower() not in {x.lower() for x in merged_ucs}:
            merged_ucs.append(clean_uc)
        if len(merged_ucs) >= 6:
            break
    personalized["use_cases"] = merged_ucs

    # Specialize flow steps with prompt nouns/phrases while preserving canonical domain_label
    title_clean = _sanitize_label(project_title, 28)
    if spec_e1 and domain.get("key") != "custom":
        personalized["flow_steps"] = [
            f"{actor_p} Opens {title_clean}",
            phrases[0] if len(phrases) > 0 else f"Submit {spec_e1} Input",
            f"Run {spec_e1} & {domain.get('seq_service', 'Core Engine')}",
            phrases[1] if len(phrases) > 1 else f"Evaluate {spec_e2 or 'Business Rules'}",
            f"Persist to {personalized['er_fields'][-1][0] if personalized['er_fields'] else 'Database'}",
            caps[0] if caps else f"Deliver {spec_e2 or spec_e1} Summary",
        ]
    elif domain.get("key") == "custom" and phrases:
        personalized["flow_steps"] = [
            f"{actor_p} Opens {title_clean}",
            phrases[0] if len(phrases) > 0 else domain["flow_steps"][1],
            phrases[1] if len(phrases) > 1 else domain["flow_steps"][2],
            domain["flow_steps"][3],
            caps[0] if caps else domain["flow_steps"][4],
            domain["flow_steps"][5],
        ]

    # Deeply customize Sequence Diagram metadata so route, service, external call & DB write differ per project
    slug_src = (spec_e1 or personalized["er_fields"][-1][0] if personalized["er_fields"] else "records").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug_src).strip("-") or "records"
    action_src = phrases[0] if phrases else domain.get("seq_action", f"Submit {slug}")
    personalized["seq_action"] = _sanitize_label(action_src, 36)
    personalized["seq_endpoint"] = f"POST /api/v1/{slug}s/execute"
    if spec_e1 and spec_e1.lower() not in domain.get("seq_service", "").lower():
        personalized["seq_service"] = _sanitize_label(f"{spec_e1} {domain.get('seq_service', 'Service')}", 40)
    if domain.get("key") == "custom" and caps and caps[0].lower() not in domain.get("seq_ext", "").lower():
        personalized["seq_ext"] = _sanitize_label(caps[0], 32)
    personalized["seq_db_op"] = _sanitize_label(
        f"INSERT {spec_e1 or slug.title()} + {personalized['er_fields'][1][0] if len(personalized['er_fields']) > 1 else 'Record'}",
        38,
    )
    personalized["seq_return"] = _sanitize_label(
        f"Show {spec_e2 or spec_e1 or domain['entities'][1]} status",
        34,
    )
    personalized["idea_caps"] = caps
    personalized["spec_e1"] = spec_e1
    personalized["spec_e2"] = spec_e2
    personalized["full_idea"] = combined_text
    return personalized


def _build_diagrams(
    project_title: str,
    domain: dict[str, Any],
    short_idea: str,
    *,
    preferred_stack: str = "",
) -> dict[str, str]:
    safe_title = _sanitize_label(project_title or domain["label"], 32)
    extra = _sanitize_label(domain["extra_service"], 36)
    seq_svc = _sanitize_label(domain.get("seq_service", "Domain Service"), 40)
    seq_action = _sanitize_label(domain.get("seq_action", "Execute core workflow"), 36)
    seq_endpoint = _sanitize_label(domain.get("seq_endpoint", "POST /api/v1/workflow"), 34)
    seq_ext = _sanitize_label(domain.get("seq_ext", extra), 28)
    seq_ext_action = _sanitize_label(domain.get("seq_ext_action", "Process event & return result"), 36)
    seq_db_op = _sanitize_label(domain.get("seq_db_op", "Transactional Insert & Update"), 38)
    seq_return = _sanitize_label(domain.get("seq_return", "Updated Screen + Status"), 34)
    actor_primary, actor_secondary = domain.get("actors", ("Primary User", "Admin / Operator"))
    actor_p = _sanitize_label(actor_primary, 24)
    actor_s = _sanitize_label(actor_secondary, 24)
    fe_label, be_label, db_label = _parse_preferred_stack(preferred_stack, domain)
    fe_short = _sanitize_label(fe_label.split("(")[0].strip(), 26)
    be_short = _sanitize_label(be_label.split("(")[0].strip(), 26)
    db_short = _sanitize_label(db_label.split("(")[0].strip(), 24)

    full_idea = domain.get("full_idea", short_idea).lower()
    caps = domain.get("idea_caps") or _detect_idea_capabilities(full_idea)
    spec_e1 = domain.get("spec_e1", "")

    # 1. System Architecture — topology & storage/worker nodes vary per capabilities & domain
    arch_lines = [
        "flowchart LR",
        f'    U(["{actor_p}"]) --> FE["{fe_short}"]',
        f'    A(["{actor_s}"]) --> FE',
        f'    FE --> API["{be_short}"]',
        '    API --> AUTH["Auth & RBAC Guard"]',
        f'    API --> SVC["{seq_svc}"]',
        f'    SVC --> DB[("{db_short}")]',
    ]
    if spec_e1 and spec_e1.lower() not in seq_svc.lower():
        spec_mod = _sanitize_label(f"{spec_e1} Processor", 26)
        arch_lines.append(f'    SVC --> MOD["{spec_mod}"]')
        arch_lines.append("    MOD --> DB")

    if _has_any_keyword(full_idea, ("image", "photo", "video", "audio", "stem", "pdf", "upload", "file", "resume", "scan", "leaf")):
        arch_lines.append('    SVC --> BLOB[("Media / Object Storage")]')
    if _has_any_keyword(full_idea, ("ai", "ml", "rag", "llm", "predict", "prediction", "recommendation", "churn", "matching", "vector")):
        arch_lines.append('    SVC --> VEC[("Feature / Vector Store")]')
    if domain.get("key") in ("booking_travel", "ecommerce", "social", "delivery") or _has_any_keyword(full_idea, ("lock", "realtime", "real-time", "live", "websocket", "cache", "chat")):
        arch_lines.append('    SVC --> CACHE[("Redis Cache / Event Bus")]')
    if _has_any_keyword(full_idea, ("alert", "reminder", "notification", "email", "sms", "report", "analytics", "schedule", "certificate")):
        arch_lines.append('    SVC --> QUEUE["Async Alert / Job Worker"]')

    arch_lines.append(f'    SVC --> EXT["{extra}"]')
    for idx, cap in enumerate(caps[:2], start=1):
        cap_clean = _sanitize_label(cap, 28)
        if cap_clean.lower() not in extra.lower():
            arch_lines.append(f'    SVC --> CAP{idx}["{cap_clean}"]')
    architecture = "\n".join(arch_lines)

    # 2. ER Database Schema — real domain entities + idea-specific tables
    er_lines = ["erDiagram"]
    for src, dst, rel_label in domain.get("er_rels", []):
        er_lines.append(f"    {src} ||--o{{ {dst} : {_snake_rel(rel_label)}")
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
        f'    S(["Start: {safe_title}"]) --> N1["1. {_sanitize_label(flow_steps[0], 34)}"]',
    ]
    for i in range(1, len(flow_steps)):
        lc_lines.append(f'    N{i} --> N{i + 1}["{i + 1}. {_sanitize_label(flow_steps[i], 34)}"]')
    lc_lines.append(f'    N{len(flow_steps)} --> E(["Done: {seq_return}"])')
    lifecycle = "\n".join(lc_lines)

    # 4. UML Sequence Diagram — tailored route, service, external action & DB write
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
            f"    UI->>API: {seq_endpoint}",
            f"    API->>SVC: Dispatch {actor_p} request",
            f"    SVC->>EXT: {seq_ext_action}",
            "    EXT-->>SVC: Verified payload",
            f"    SVC->>DB: {seq_db_op}",
            "    DB-->>SVC: Committed record",
            "    SVC-->>API: Computed response DTO",
            "    API-->>UI: 200 OK JSON",
            f"    UI-->>User: {seq_return}",
        ]
    )

    # 5. UML Class Diagram — real domain attributes, methods & idea-specific classes
    cls_lines = ["classDiagram"]
    for cname, attrs, methods in domain.get("class_spec", []):
        cls_lines.append(f"    class {cname} {{")
        for attr in attrs:
            cls_lines.append(f"        {attr}")
        for meth in methods:
            cls_lines.append(f"        {meth}")
        cls_lines.append("    }")
    for src, dst, card1, card2, label in domain.get("class_rels", []):
        cls_lines.append(f'    {src} "{card1}" --> "{card2}" {dst} : {_sanitize_label(label, 28)}')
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


_SVG_CACHE_MAX = 96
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


def _cache_svg_result(code: str, result: dict[str, str]) -> dict[str, str]:
    with _svg_cache_lock:
        _svg_cache[code] = result
        _svg_cache.move_to_end(code)
        while len(_svg_cache) > _SVG_CACHE_MAX:
            _svg_cache.popitem(last=False)
    return result


def render_diagram_via_public_api(code: str) -> dict[str, str]:
    """Fetch rendered SVG from multiple public diagram APIs with automatic failover:
    1. kroki.io (POST raw Mermaid)
    2. mermaid.ink (GET pako-deflated JSON)
    3. Optional configured KROKI_MIRROR_URL (POST)
    4. kroki.io (GET zlib-deflated URL)
    5. mermaid.ink (GET raw base64url)
    Falls back to frontend local mermaid.js if all external renderers are unreachable.
    """
    with _svg_cache_lock:
        cached = _svg_cache.get(code)
        if cached is not None:
            _svg_cache.move_to_end(code)
            return cached

    headers = {"User-Agent": "A-Z-Project-Assistant/1.0"}

    # 1. Kroki.io (POST raw Mermaid text -> SVG)
    try:
        resp = httpx.post(
            "https://kroki.io/mermaid/svg",
            content=code.encode("utf-8"),
            headers={"Content-Type": "text/plain", **headers},
            timeout=10.0,
        )
        if resp.status_code == 200 and "<svg" in resp.text:
            return _cache_svg_result(code, {"svg": _sanitize_svg(resp.text), "source": "kroki.io"})
    except Exception:
        pass

    # 2. mermaid.ink (official pako-deflated JSON payload -> SVG)
    try:
        pako_payload = json.dumps({"code": code, "mermaid": {"theme": "default"}}).encode("utf-8")
        pako_encoded = base64.urlsafe_b64encode(zlib.compress(pako_payload, 9)).decode("ascii")
        resp = httpx.get(
            f"https://mermaid.ink/svg/pako:{pako_encoded}",
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code == 200 and "<svg" in resp.text:
            return _cache_svg_result(code, {"svg": _sanitize_svg(resp.text), "source": "mermaid.ink"})
    except Exception:
        pass

    # 3. Optional Kroki mirror URL (if configured in environment)
    mirror_base = (settings.kroki_mirror_url or "").strip().rstrip("/")
    if mirror_base:
        try:
            resp = httpx.post(
                f"{mirror_base}/mermaid/svg",
                content=code.encode("utf-8"),
                headers={"Content-Type": "text/plain", **headers},
                timeout=10.0,
            )
            if resp.status_code == 200 and "<svg" in resp.text:
                return _cache_svg_result(code, {"svg": _sanitize_svg(resp.text), "source": "kroki-mirror"})
        except Exception:
            pass

    # 4. Kroki.io GET fallback (zlib + base64url)
    try:
        kroki_b64 = base64.urlsafe_b64encode(zlib.compress(code.encode("utf-8"), 9)).decode("ascii")
        resp = httpx.get(
            f"https://kroki.io/mermaid/svg/{kroki_b64}",
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code == 200 and "<svg" in resp.text:
            return _cache_svg_result(code, {"svg": _sanitize_svg(resp.text), "source": "kroki.io-get"})
    except Exception:
        pass

    # 5. mermaid.ink raw base64url fallback
    try:
        encoded = base64.urlsafe_b64encode(code.encode("utf-8")).decode("ascii")
        resp = httpx.get(
            f"https://mermaid.ink/svg/{encoded}",
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code == 200 and "<svg" in resp.text:
            return _cache_svg_result(code, {"svg": _sanitize_svg(resp.text), "source": "mermaid.ink"})
    except Exception:
        pass

    return {"svg": "", "source": "fallback_local"}


def collect_blueprint_context_hints(db: Session, project: Project) -> str:
    """Gather linked repo and accepted/pending requirement titles to enrich sparse/imported ideas."""
    hints: list[str] = []
    repo = db.scalar(select(GitHubRepository).where(GitHubRepository.project_id == project.id))
    if repo and repo.repo_name:
        hints.append(repo.repo_name.replace("_", " ").replace("-", " "))
    reqs = db.scalars(select(Requirement).where(Requirement.project_id == project.id)).all()
    for r in reqs[:4]:
        if r.title and "github" not in r.title.lower():
            hints.append(r.title)
    return "; ".join(hints)


def _build_deterministic_blueprint(
    project: Project,
    idea: str,
    target_users: str,
    preferred_stack: str,
    context_hints: str = "",
) -> dict[str, Any]:
    effective_idea = f"{idea} {context_hints}".strip() if context_hints and len(idea.strip()) < 90 else idea
    domain_input = (
        f"{project.title} {effective_idea}"
        if idea.strip().lower().startswith("imported directly from") or len(_extract_idea_terms(effective_idea, 4)) < 3
        else effective_idea
    )
    base_domain = _detect_domain(domain_input)
    domain = _personalize_domain_with_idea(
        base_domain,
        project_title=project.title,
        idea=idea,
        target_users=target_users,
        context_hints=context_hints,
    )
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
        "schema_version": BLUEPRINT_SCHEMA_VERSION,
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
    if len(stripped) < 25:
        return False
    return any(stripped.startswith(p) for p in expected_prefixes)


def _call_openai_compatible_json(
    url: str,
    api_key: str,
    model: str,
    prompt: str,
    extra_headers: dict[str, str] | None = None,
) -> str | None:
    headers = {"Authorization": f"Bearer {api_key}", **(extra_headers or {})}
    resp = httpx.post(
        url,
        headers=headers,
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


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

    # 1. Google Gemini (free tier supported via AI Studio key)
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

    # 2. Groq (free tier Llama 3.3 failover)
    if raw_text is None and settings.groq_api_key:
        try:
            raw_text = _call_openai_compatible_json(
                "https://api.groq.com/openai/v1/chat/completions",
                settings.groq_api_key,
                settings.groq_model,
                prompt,
            )
            provider = "groq"
        except Exception:
            raw_text = None

    # 3. OpenRouter (:free models failover)
    if raw_text is None and settings.openrouter_api_key:
        try:
            raw_text = _call_openai_compatible_json(
                "https://openrouter.ai/api/v1/chat/completions",
                settings.openrouter_api_key,
                settings.openrouter_model,
                prompt,
                extra_headers={"X-Title": "A-Z Project Assistant"},
            )
            provider = "openrouter"
        except Exception:
            raw_text = None

    # 4. OpenAI failover
    if raw_text is None and settings.openai_api_key:
        try:
            raw_text = _call_openai_compatible_json(
                "https://api.openai.com/v1/chat/completions",
                settings.openai_api_key,
                settings.openai_model,
                prompt,
            )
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
        merged["schema_version"] = BLUEPRINT_SCHEMA_VERSION
        merged["provider"] = provider
        return merged
    except Exception:
        return None


def generate_project_blueprint(
    project: Project,
    idea: str,
    target_users: str = "",
    preferred_stack: str = "",
    context_hints: str = "",
) -> dict[str, Any]:
    """Generate a complete project context blueprint including 6 UML & architecture diagrams."""
    fallback = _build_deterministic_blueprint(
        project, idea, target_users, preferred_stack, context_hints=context_hints
    )
    if any((settings.gemini_api_key, settings.groq_api_key, settings.openrouter_api_key, settings.openai_api_key)):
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
