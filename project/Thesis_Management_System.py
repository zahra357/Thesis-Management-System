"""
Thesis Management System

This project is a command-line based system for managing the full process of university theses. 
It supports student and professor roles, including thesis request submission, defense scheduling, 
reviewer assignment, scoring, and archive search. Data is stored in JSON files, with 
thesis documents managed as PDF/JPG. The system demonstrates modular design, 
object-oriented programming, basic validation, and user interaction in Python.

"""

import json
import os
import shutil
import hashlib
import datetime
import smtplib
import re
import subprocess
from email.mime.text import MIMEText
from pathlib import Path
from typing import List, Optional
import emoji
import sys

import time
import random

def clear():
    """Cross-platform terminal clear."""
    os.system("cls" if os.name == "nt" else "clear")


# --- Emoji helper
def E(s: str) -> str:
    """Return emoji string (alias language)."""
    return emoji.emojize(s, language="alias")

# --- File layout
DATA_DIR = "data"
Path(DATA_DIR).mkdir(exist_ok=True)
USERS_FILE = os.path.join(DATA_DIR, "users.json")
COURSES_FILE = os.path.join(DATA_DIR, "courses.json")
THESIS_REQUESTS_FILE = os.path.join(DATA_DIR, "thesis_requests.json")
DEFENSE_REQUESTS_FILE = os.path.join(DATA_DIR, "defense_requests.json")
COMPLETED_THESES_FILE = os.path.join(DATA_DIR, "completed_theses.json")
FILES_DIR = os.path.join(DATA_DIR, "thesis_files")
Path(FILES_DIR).mkdir(exist_ok=True)

# --- Email (simulated)
EMAIL_SENDER = "system@example.com"
SMTP_SERVER = "smtp.example.com"
SMTP_PORT = 587
SMTP_USER = "user@example.com"
SMTP_PASSWORD = "password"

# --- Utilities

def hash_password(password: str) -> str:
    """Return SHA-256 hex digest of the password."""
    return hashlib.sha256(password.encode()).hexdigest()


def send_email(recipient: str, subject: str, body: str) -> None:
    """Send a plain-text email (prints result to stdout).

    Credentials and server values are placeholders for production use.
    """
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = EMAIL_SENDER
        msg["To"] = recipient
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(EMAIL_SENDER, recipient, msg.as_string())
        print(f"{E(':envelope_with_arrow:')} Email sent to {recipient}")
    except Exception as e:
        print(f"{E(':warning:')} Failed to send email: {e}")

# --- Validators

def validate_email(email: str) -> bool:
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return bool(re.match(pattern, email))


def validate_year(year) -> bool:
    try:
        year = int(year)
        current_year = datetime.datetime.now().year
        return 2000 <= year <= current_year + 5
    except Exception:
        return False


def validate_semester(semester: str) -> bool:
    return semester in ["1", "2"]


def validate_capacity(capacity) -> bool:
    try:
        capacity = int(capacity)
        return 0 <= capacity <= 100
    except Exception:
        return False


def validate_grade(grade) -> bool:
    try:
        grade = float(grade)
        return 0 <= grade <= 20
    except Exception:
        return False

# --- Simple table printer (lightweight dashboard)

def print_table(headers: List[str], rows: List[List[str]]) -> None:
    """Print a simple left-aligned table.

    Avoids external dependencies and looks neat in most CLIs.
    """
    # compute column widths
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    # header
    header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    sep_line = "-+-".join('-' * widths[i] for i in range(len(widths)))
    print(header_line)
    print(sep_line)
    # rows
    for row in rows:
        print(" | ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(row)))

# --- Numbered choice UI (used everywhere)

def prompt_numbered_choice(options: List[str], header: str = "", allow_back: bool = True) -> Optional[int]:
    if header:
        print("\n" + header)
    for idx, opt in enumerate(options, start=1):
        print(f"  {idx}. {opt}")
    if allow_back:
        print("  0. Back")

    min_choice = 0 if allow_back else 1
    max_choice = len(options)

    while True:
        choice = input(f"Choose ({min_choice}-{max_choice}): ")
        if choice.isdigit():
            n = int(choice)
            if allow_back and n == 0:
                return None
            if 1 <= n <= len(options):
                return n - 1
        print(f"{E(':warning:')} Invalid choice — enter the number of your selection.")

# --- Lightweight data containers
class User:
    def __init__(self, user_id: str, password: str, role: str, email: str, name: str):
        self.user_id = user_id
        self.password = hash_password(password)
        self.role = role
        self.email = email
        self.name = name


class Course:
    def __init__(self, course_id: str, title: str, professor_id: str, year: int, semester: str, capacity: int, resources, sessions, units):
        self.course_id = course_id
        self.title = title
        self.professor_id = professor_id
        self.year = year
        self.semester = semester
        self.capacity = capacity
        self.resources = resources
        self.sessions = sessions
        self.units = units


class ThesisRequest:
    def __init__(self, request_id: str, student_id: str, course_id: str, request_date: str, status: str = "Pending"):
        self.request_id = request_id
        self.student_id = student_id
        self.course_id = course_id
        self.request_date = request_date
        self.status = status


class DefenseRequest:
    def __init__(self, request_id: str, student_id: str, course_id: str, submission_date: str, title: str, abstract: str, keywords: List[str], pdf_path: str, cover_page_path: str, last_page_path: str, status: str = "Pending"):
        self.request_id = request_id
        self.student_id = student_id
        self.course_id = course_id
        self.submission_date = submission_date
        self.title = title
        self.abstract = abstract
        self.keywords = keywords
        self.pdf_path = pdf_path
        self.cover_page_path = cover_page_path
        self.last_page_path = last_page_path
        self.status = status
        self.defense_date = None
        self.internal_reviewer = None
        self.external_reviewer = None
        self.attendees = []
        self.scores = {'supervisor': None, 'internal': None, 'external': None}
        self.result = None
        self.final_grade = None

#=========================================================================================================================================================
# ---------- Terminal celebration animations ----------
def fuse_animation(length=30, delay=0.08):
    """Short burning fuse animation (bomb -> BOOM)."""
    colors = ["\033[31m", "\033[33m", "\033[91m", "\033[93m"]
    reset = "\033[0m"
    for i in range(length):
        clear()
        flame = random.choice(colors) + "*" + reset
        wick = "." * (length - i - 1)
        print("💣" + flame + wick)
        time.sleep(delay)
    clear()
    print("💣💥 BOOOOM!\n")
    time.sleep(0.7)

# small, compact fireworks (the one you liked)
FW_WIDTH, FW_HEIGHT = 100, 20
FW_COLORS = ["\033[31m", "\033[32m", "\033[33m", "\033[34m", "\033[35m", "\033[36m"]

class _RocketAnim:
    def __init__(self, width=FW_WIDTH, height=FW_HEIGHT):
        self.x = random.randint(10, width-10)
        self.target_y = random.randint(4, height-5)
        self.y = height - 1
        self.delay = random.randint(0, 20)
        self.exploded = False
        self.finished = False
        self.width = width
        self.height = height

    def update(self):
        if self.finished:
            return []
        if self.delay > 0:
            self.delay -= 1
            return []
        if not self.exploded:
            if self.y > self.target_y:
                self.y -= 1
                return [(self.x, self.y, "|")]
            else:
                self.exploded = True
                self.explosion_step = 0
        # compact explosion frames (keeps it tidy)
        frames = ["*", "o", ".", " "]
        if self.exploded:
            char = frames[self.explosion_step]
            color = random.choice(FW_COLORS)
            chars = [
                (self.x, self.target_y-1, color + char + "\033[0m"),
                (self.x, self.target_y+1, color + char + "\033[0m"),
                (self.x-2, self.target_y, color + char + "\033[0m"),
                (self.x, self.target_y, color + char + "\033[0m"),
                (self.x+2, self.target_y, color + char + "\033[0m"),
            ]
            color2 = random.choice(FW_COLORS)
            chars += [
                (self.x-1, self.target_y-1, color2 + char + "\033[0m"),
                (self.x+1, self.target_y-1, color2 + char + "\033[0m"),
                (self.x-1, self.target_y+1, color2 + char + "\033[0m"),
                (self.x+1, self.target_y+1, color2 + char + "\033[0m"),
            ]
            self.explosion_step += 1
            if self.explosion_step >= len(frames):
                self.finished = True
            return chars
        return []

def run_fireworks(num_rockets=6, speed=0.15, width=FW_WIDTH, height=FW_HEIGHT):
    rockets = [_RocketAnim(width=width, height=height) for _ in range(num_rockets)]
    while any(not r.finished for r in rockets):
        clear()
        grid = [[" "] * width for _ in range(height)]
        for r in rockets:
            for (x, y, ch) in r.update():
                if 0 <= y < height and 0 <= x < width:
                    grid[y][x] = ch
        for row in grid:
            print("".join(row))
        time.sleep(speed)

def grand_finale(iterations=5, chars_count=140, width=FW_WIDTH, height=FW_HEIGHT):
    colors = FW_COLORS
    for _ in range(iterations):
        clear()
        grid = [[" "] * width for _ in range(height)]
        for _ in range(chars_count):
            x = random.randint(0, width-1)
            y = random.randint(0, height-1)
            # leave center clear for the message
            if abs(x - width//2) < 18 and abs(y - height//2) < 3:
                continue
            ch = random.choice(["*", "o", "+", "x"])
            color = random.choice(colors)
            grid[y][x] = color + ch + "\033[0m"
        msg = "✨🎉🎇   CONGRATULATIONS   🎇🎉✨"
        start_x = max(0, (width - len(msg)) // 2)
        mid_y = height // 2
        for i, ch in enumerate(msg):
            grid[mid_y][start_x + i] = "\033[33m" + ch + "\033[0m"
        for row in grid:
            print("".join(row))
        time.sleep(0.45)
    clear()
    print("✨🎉🎇   CONGRATULATIONS   🎇🎉✨")

#==========================================================================================================================================================
#==========================================================================================================================================================

# --- Core application
class ThesisManagementSystem:
    def __init__(self):
        self.load_data()

    def load_data(self):
        # Ensure files exist
        for fpath, key in [
            (USERS_FILE, "users"),
            (COURSES_FILE, "courses"),
            (THESIS_REQUESTS_FILE, "requests"),
            (DEFENSE_REQUESTS_FILE, "defense_requests"),
            (COMPLETED_THESES_FILE, "theses"),
        ]:
            if not os.path.exists(fpath):
                with open(fpath, "w") as f:
                    json.dump({key: []}, f)

        with open(USERS_FILE, "r") as f:
            self.users = json.load(f)["users"]
        with open(COURSES_FILE, "r") as f:
            self.courses = json.load(f)["courses"]
        with open(THESIS_REQUESTS_FILE, "r") as f:
            self.thesis_requests = json.load(f)["requests"]
        with open(DEFENSE_REQUESTS_FILE, "r") as f:
            self.defense_requests = json.load(f)["defense_requests"]
        with open(COMPLETED_THESES_FILE, "r") as f:
            self.completed_theses = json.load(f)["theses"]

    def save_data(self):
        with open(USERS_FILE, "w") as f:
            json.dump({"users": self.users}, f, indent=4)
        with open(COURSES_FILE, "w") as f:
            json.dump({"courses": self.courses}, f, indent=4)
        with open(THESIS_REQUESTS_FILE, "w") as f:
            json.dump({"requests": self.thesis_requests}, f, indent=4)
        with open(DEFENSE_REQUESTS_FILE, "w") as f:
            json.dump({"defense_requests": self.defense_requests}, f, indent=4)
        with open(COMPLETED_THESES_FILE, "w") as f:
            json.dump({"theses": self.completed_theses}, f, indent=4)

    # Authentication
    def login(self, user_id: str, password: str, role: str):
        hashed_password = hash_password(password)
        for user in self.users:
            if user["user_id"] == user_id and user["password"] == hashed_password and user["role"] == role:
                return user
        return None

    def change_password(self, user_id: str, new_password: str) -> None:
        for user in self.users:
            if user["user_id"] == user_id:
                user["password"] = hash_password(new_password)
                self.save_data()
                print(f"{E(':check_mark_button:')} Password changed successfully!")
                return
        print(f"{E(':warning:')} User not found.")

    # Courses selection
    def choose_course_with_capacity(self) -> Optional[str]:
        options = [f"{c['course_id']} - {c['title']} (capacity: {c.get('capacity', 0)})" for c in self.courses if c.get('capacity', 0) > 0]
        if not options:
            print(f"{E(':clipboard:')} No courses with available capacity.")
            return None
        idx = prompt_numbered_choice(options, header="Available courses:", allow_back=True)
        if idx is None:
            return None
        selected_course = [c for c in self.courses if c.get('capacity', 0) > 0][idx]
        print("--- Selected course ---")
        print(f"Course ID: {selected_course['course_id']}")
        print(f"Title: {selected_course['title']}")
        print(f"Professor: {self.get_user_name(selected_course['professor_id'])}")
        print(f"Year/Semester: {selected_course.get('year')}/{selected_course.get('semester')}")
        print(f"Capacity: {selected_course.get('capacity')}")
        confirm = prompt_numbered_choice(["Send thesis request", "Cancel"], header="What do you want to do?", allow_back=False)
        if confirm == 0:
            return selected_course['course_id']
        return None

    # Thesis requests (student)
    def request_thesis(self, student_id: str, course_id: str) -> None:
        course = next((c for c in self.courses if c["course_id"] == course_id and c.get('capacity', 0) > 0), None)
        if not course:
            print(f"{E(':warning:')} Course not available or no capacity.")
            return
        request_id = f"req_{len(self.thesis_requests) + 1}"
        request = {
            "request_id": request_id,
            "student_id": student_id,
            "course_id": course_id,
            "request_date": datetime.datetime.now().isoformat(),
            "status": "Pending",
        }
        self.thesis_requests.append(request)
        course["capacity"] -= 1
        self.save_data()
        print(f"{E(':check_mark_button:')} Thesis request submitted.")

    def view_thesis_request_status(self, student_id: str) -> None:
        requests = [r for r in self.thesis_requests if r["student_id"] == student_id]
        if not requests:
            print(f"{E(':clipboard:')} No thesis requests found.")
            return
        for req in requests:
            course = next((c for c in self.courses if c["course_id"] == req["course_id"]), None)
            print(f"{E(':clipboard:')} {req['request_id']} — {course['title']} — {req['status']} — {req['request_date']}")

    # Defense submission (student)
    def choose_approved_thesis_for_student(self, student_id: str) -> Optional[str]:
        options = []
        approved = [r for r in self.thesis_requests if r['student_id'] == student_id and r['status'] == 'Approved']
        for r in approved:
            c = next((c for c in self.courses if c['course_id'] == r['course_id']), None)
            options.append(f"{r['request_id']} - {c['course_id']} : {c['title']}")
        if not options:
            print(f"{E(':clipboard:')} No approved thesis requests available for defense submission.")
            return None
        idx = prompt_numbered_choice(options, header="Approved thesis requests:", allow_back=True)
        if idx is None:
            return None
        return approved[idx]['course_id']

    def can_submit_defense(self, student_id: str, course_id: str) -> bool:
        request = next((r for r in self.thesis_requests if r["student_id"] == student_id and r["course_id"] == course_id and r["status"] == "Approved"), None)
        if not request:
            print(f"{E(':warning:')} No approved thesis request found.")
            return False
        request_date = datetime.datetime.fromisoformat(request["request_date"])
        if (datetime.datetime.now() - request_date).days < 90:
            print(f"{E(':warning:')} Cannot submit defense request before 3 months.")
            return False
        return True

    def submit_defense_request(self, student_id: str, course_id: str, title: str, abstract: str, keywords: List[str], pdf_file: str, cover_page: str, last_page: str) -> None:
        """
        Copy provided files into the system folder and register the defense request.
        Files must exist on the student's machine; they will be copied into data/thesis_files/.

        This version enforces file formats:
        - Thesis file must be .pdf
        - Cover and last page must be .jpg or .jpeg
        """
        # Validate that source files exist
        missing = []
        for src, label in [(pdf_file, "PDF"), (cover_page, "Cover page"), (last_page, "Last page")]:
            if not os.path.exists(src):
                missing.append(f"{label} not found: {src}")
        if missing:
            for msg in missing:
                print(f"{E(':warning:')} {msg}")
            print(f"{E(':warning:')} Defense submission aborted due to missing files.")
            return

        # Validate extensions (strict but practical)
        pdf_ext = os.path.splitext(pdf_file)[1].lower()
        cover_ext = os.path.splitext(cover_page)[1].lower()
        last_ext = os.path.splitext(last_page)[1].lower()

        allowed_cover = {'.jpg', '.jpeg'}

        errors = []
        if pdf_ext != '.pdf':
            errors.append(f"Thesis file must be a PDF (.pdf). Given: {pdf_ext}")
        if cover_ext not in allowed_cover:
            errors.append(f"Cover page must be JPG/JPEG (.jpg/.jpeg). Given: {cover_ext}")
        if last_ext not in allowed_cover:
            errors.append(f"Last page must be JPG/JPEG (.jpg/.jpeg). Given: {last_ext}")

        if errors:
            for e in errors:
                print(f"{E(':warning:')} {e}")
            print(f"{E(':warning:')} Defense submission aborted due to invalid file formats.")
            return

        # Prepare destination paths with preserved extensions
        pdf_path = os.path.join(FILES_DIR, f"{student_id}_{course_id}_thesis{pdf_ext}")
        cover_path = os.path.join(FILES_DIR, f"{student_id}_{course_id}_cover{cover_ext}")
        last_path = os.path.join(FILES_DIR, f"{student_id}_{course_id}_last{last_ext}")

        # Copy files (overwrite if already present — predictable behavior)
        try:
            shutil.copy(pdf_file, pdf_path)
            shutil.copy(cover_page, cover_path)
            shutil.copy(last_page, last_path)
        except Exception as e:
            print(f"{E(':warning:')} Failed to copy files: {e}")
            return

        defense_request = {
            "request_id": f"def_{len(self.defense_requests) + 1}",
            "student_id": student_id,
            "course_id": course_id,
            "submission_date": datetime.datetime.now().isoformat(),
            "title": title,
            "abstract": abstract,
            "keywords": keywords,
            "pdf_path": pdf_path,
            "cover_page_path": cover_path,
            "last_page_path": last_path,
            "status": "Pending",
            "defense_date": None,
            "internal_reviewer": None,
            "external_reviewer": None,
            "attendees": [],
            "scores": {'supervisor': None, 'internal': None, 'external': None},
            "result": None,
            "final_grade": None,
        }
        self.defense_requests.append(defense_request)
        self.save_data()
        print(f"{E(':file_folder:')} {E(':check_mark_button:')} Defense request submitted and files stored.")

    def view_defense_request_status(self, student_id: str) -> None:
        requests = [r for r in self.defense_requests if r["student_id"] == student_id]
        if not requests:
            print(f"{E(':clipboard:')} No defense requests found.")
            return
        for req in requests:
            course = next((c for c in self.courses if c["course_id"] == req["course_id"]), None)
            print(f"{E(':clipboard:')} {req['request_id']} — {course['title']} — {req['status']} — {req['submission_date']}")
            if req["defense_date"]:
                print(f"  {E(':calendar:')} Defense Date: {req['defense_date']}")
            if req["result"]:
                print(f"  {E(':trophy:')} Result: {req['result']}, Grade: {req['final_grade']}")

    def view_defense_result(self, student_id: str) -> None:
        """
        Show completed theses for the student, let them choose one.
        If the chosen defense is accepted -> run celebration (fuse -> fireworks -> grand finale).
        If not accepted -> print available score details and a polite apology message.
        """
        theses = [t for t in self.completed_theses if t.get("student_id") == student_id]
        if not theses:
            print(f"{E(':clipboard:')} No completed theses found.")
            return

        options = []
        for t in theses:
            grade = t.get("final_grade", "N/A")
            result = t.get("result", "N/A")
            options.append(f"{t.get('thesis_id','?')} - {t.get('title','Untitled')} — {result} — {grade}")

        idx = prompt_numbered_choice(options, header="Completed defenses (select to view):", allow_back=True)
        if idx is None:
            return

        thesis = theses[idx]
        result_val = (thesis.get("result") or "").lower()

        # Acceptance detection: check result field for typical pass values
        accepted = result_val in ("approved", "pass", "passed", "accepted", "ok", "success")

        if accepted:
            # celebration: fuse -> small boom -> fireworks -> grand finale
            try:
                fuse_animation()
                run_fireworks(num_rockets=6, speed=0.15, width=FW_WIDTH, height=FW_HEIGHT)
                grand_finale(iterations=5, chars_count=120, width=FW_WIDTH, height=FW_HEIGHT)
            except Exception as e:
                # fail gracefully if terminal doesn't like ANSI or something else
                clear()
                print(f"{E(':trophy:')} CONGRATULATIONS! (animation failed: {e})")
        else:
            # Not accepted — try to show detailed scores if available
            clear()
            print(f"\n{E(':warning:')} Sorry — this defense is NOT approved.\n")

            # Try to locate the original defense request (may still exist in defense_requests)
            dr = next((d for d in self.defense_requests if d.get("student_id") == thesis.get("student_id") and d.get("course_id") == thesis.get("course_id")), None)
            if dr:
                print("Detailed scores (from defense request):")
                scores = dr.get("scores", {})
                print(f"  Internal reviewer: {scores.get('internal') if scores.get('internal') is not None else 'Not entered'}")
                print(f"  External reviewer: {scores.get('external') if scores.get('external') is not None else 'Not entered'}")
                print(f"  Supervisor        : {scores.get('supervisor') if scores.get('supervisor') is not None else 'Not entered'}")
                if dr.get("result"):
                    print(f"\nDecision: {dr.get('result')}")
            else:
                # Fallback: maybe completed_theses contains some fields
                if any(k in thesis for k in ("internal_reviewer", "external_reviewer", "final_grade")):
                    print("Available summary:")
                    print(f"  Final grade: {thesis.get('final_grade', 'N/A')}")
                    print(f"  Result     : {thesis.get('result', 'N/A')}")
                else:
                    print("No detailed reviewer scores available for this record.")

            print("\nBetter luck next time. 🙏")


    # Grading helper
    def calculate_grade_letter(self, score: float) -> str:
        if 17 <= score <= 20:
            return "A"
        elif 13 <= score < 17:
            return "B"
        elif 10 <= score < 13:
            return "C"
        else:
            return "D"

    # Helper: get user name by id
    def get_user_name(self, user_id: str) -> str:
        user = next((u for u in self.users if u.get("user_id") == user_id), None)
        return user.get("name") if user else user_id

    # File opener
    def open_file(self, file_path: str) -> None:
        """Open a file using the platform default application."""
        if not os.path.exists(file_path):
            print(f"{E(':warning:')} File not found: {file_path}")
            return
        try:
            if os.name == 'nt':
                os.startfile(file_path)  # type: ignore
            elif sys.platform == 'darwin':
                subprocess.run(["open", file_path])
            else:
                subprocess.run(["xdg-open", file_path])
            print(f"{E(':file_folder:')} Opened: {file_path}")
        except Exception as e:
            print(f"{E(':warning:')} Failed to open file: {e}")

    # Search 
    def search_theses(self, query: str, search_by: str) -> None:
        """
        Search and print full details for each matching thesis (no table).
        Prints: Title, Abstract, Keywords, Author, Year/Semester, Reviewers,
        Supervisor, File Path, Score, Grade (A/B/C/D).
        """
        results = []
        q = query.lower()
        for thesis in self.completed_theses:
            prof_name = self.get_user_name(thesis.get("professor_id", ""))
            if search_by == "title" and q in thesis.get("title", "").lower():
                results.append(thesis)
            elif search_by == "professor" and (q in prof_name.lower() or q in (thesis.get("professor_id") or "").lower()):
                results.append(thesis)
            elif search_by == "keywords" and any(q in k.lower() for k in thesis.get("keywords", [])):
                results.append(thesis)
            elif search_by == "author":
                student_name = self.get_user_name(thesis.get("student_id", ""))
                if q in student_name.lower() or q in (thesis.get("student_id") or "").lower():
                    results.append(thesis)
            elif search_by == "year" and q == str(thesis.get("year", "")).lower():
                results.append(thesis)
            elif search_by == "reviewers":
                internal = thesis.get("internal_reviewer")
                external = thesis.get("external_reviewer")
                int_name = self.get_user_name(internal) if internal else ""
                ext_name = self.get_user_name(external) if external else ""
                if q in int_name.lower() or q in ext_name.lower() or q in (internal or "").lower() or q in (external or "").lower():
                    results.append(thesis)

        if not results:
            print(f"{E(':magnifying_glass_tilted_right:')} No matching theses found.")
            return

        for idx, t in enumerate(results, start=1):
            print("\n" + "="*60)
            print(f"Result #{idx}")
            print("-"*60)
            print(f"Title       : {t.get('title', 'N/A')}")
            print(f"Abstract    : {t.get('abstract', 'N/A')}")
            kws = ", ".join(t.get('keywords', [])) if t.get('keywords') else "N/A"
            print(f"Keywords    : {kws}")
            print(f"Author      : {self.get_user_name(t.get('student_id'))} ({t.get('student_id', 'N/A')})")
            print(f"Year/Semester: {t.get('year', 'N/A')}/{t.get('semester', 'N/A')}")
            internal_rev = t.get('internal_reviewer')
            external_rev = t.get('external_reviewer')
            reviewers = []
            if internal_rev:
                reviewers.append(self.get_user_name(internal_rev))
            if external_rev:
                reviewers.append(self.get_user_name(external_rev))
            print(f"Reviewers   : {', '.join(reviewers) if reviewers else 'N/A'}")
            print(f"Supervisor  : {self.get_user_name(t.get('professor_id'))}")
            print(f"File Path   : {t.get('pdf_path', 'N/A')}")
            score = t.get('final_grade')
            score_str = f"{score:.2f}" if isinstance(score, (int, float)) else "N/A"
            grade_letter = self.calculate_grade_letter(score) if isinstance(score, (int, float)) else "N/A"
            print(f"Score       : {score_str}")
            print(f"Grade       : {grade_letter}")
            print("="*60 + "\n")

    

    # Professor features (listing/approvals)
    def view_thesis_requests(self, professor_id: str) -> List[dict]:
        requests = [r for r in self.thesis_requests if r["course_id"] in [c["course_id"] for c in self.courses if c["professor_id"] == professor_id] and r["status"] == "Pending"]
        if not requests:
            print(f"{E(':clipboard:')} No thesis requests found.")
            return []
        options = []
        for r in requests:
            student = next((u for u in self.users if u["user_id"] == r["student_id"]), None)
            course = next((c for c in self.courses if c["course_id"] == r["course_id"]), None)
            options.append(f"{r['request_id']} - {student['name']} - {course['title']} - {r['status']}")
        idx = prompt_numbered_choice(options, header="Thesis requests:", allow_back=True)
        if idx is None:
            return []
        return [requests[idx]]

    def approve_thesis_request(self, professor_id: str, request_id: str, action: str) -> None:
        request = next((r for r in self.thesis_requests if r["request_id"] == request_id), None)
        if not request:
            print(f"{E(':warning:')} Request not found.")
            return
        course = next((c for c in self.courses if c["course_id"] == request["course_id"] and c["professor_id"] == professor_id), None)
        if not course:
            print(f"{E(':warning:')} Unauthorized action.")
            return
        approved_count = len([r for r in self.thesis_requests if r["course_id"] in [c["course_id"] for c in self.courses if c["professor_id"] == professor_id] and r["status"] == "Approved"])
        if action == "approve" and approved_count >= 5:
            print(f"{E(':warning:')} Professor has reached the limit of 5 thesis supervisions.")
            return
        request["status"] = "Approved" if action == "approve" else "Rejected"
        if action == "reject":
            course["capacity"] += 1
        self.save_data()
        print(f"{E(':check_mark_button:')} Request {action}d.")

    def view_defense_requests(self, professor_id: str) -> List[dict]:
        requests = [r for r in self.defense_requests if r["course_id"] in [c["course_id"] for c in self.courses if c["professor_id"] == professor_id] and r["status"] == "Pending"]
        if not requests:
            print(f"{E(':clipboard:')} No defense requests found.")
            return []
        options = []
        for r in requests:
            student = next((u for u in self.users if u["user_id"] == r["student_id"]), None)
            options.append(f"{r['request_id']} - {student['name']} - {r['title']} - {r['status']}")
        idx = prompt_numbered_choice(options, header="Defense requests:", allow_back=True)
        if idx is None:
            return []
        return [requests[idx]]

    def _list_professors(self, exclude_ids: List[str] = None) -> List[dict]:
        profs = [u for u in self.users if u.get('role') == 'Professor']
        if exclude_ids:
            profs = [p for p in profs if p['user_id'] not in exclude_ids]
        return profs

    def view_defense_details(self, request: dict):
        print("--- Defense Request Details ---")
        print(f"Title: {request['title']}")
        print(f"Abstract: {request['abstract']}")
        print(f"Keywords: {', '.join(request.get('keywords', []))}")
        print(f"PDF Path: {request['pdf_path']}")
        print(f"Cover Page Path: {request['cover_page_path']}")
        print(f"Last Page Path: {request['last_page_path']}")
        print(f"Submission Date: {request['submission_date']}")

    def manage_defense_request(self, professor_id: str, request_id: str, action: str, defense_date: Optional[str] = None, internal_reviewer: Optional[str] = None, external_reviewer: Optional[str] = None) -> None:
        request = next((r for r in self.defense_requests if r["request_id"] == request_id), None)
        if not request:
            print(f"{E(':warning:')} Defense request not found.")
            return
        course = next((c for c in self.courses if c["course_id"] == request["course_id"] and c["professor_id"] == professor_id), None)
        if not course:
            print(f"{E(':warning:')} Unauthorized action.")
            return
        if action == "approve":
            # validate reviewers
            internal_user = next((u for u in self.users if u["user_id"] == internal_reviewer and u["role"] == "Professor"), None)
            external_user = next((u for u in self.users if u["user_id"] == external_reviewer and u["role"] == "Professor"), None)
            if not internal_user or not external_user:
                print(f"{E(':warning:')} Invalid reviewer IDs.")
                return
            if internal_reviewer == external_reviewer or internal_reviewer == professor_id or external_reviewer == professor_id:
                print(f"{E(':warning:')} Supervisor, internal reviewer, and external reviewer must be different individuals.")
                return
            internal_count = len([r for r in self.defense_requests if r.get("internal_reviewer") == internal_reviewer and r["status"] == "Approved"])
            external_count = len([r for r in self.defense_requests if r.get("external_reviewer") == external_reviewer and r["status"] == "Approved"])
            if internal_count >= 10 or external_count >= 10:
                print(f"{E(':warning:')} Reviewer has reached the limit of 10 reviews.")
                return
            # validate defense_date is today or future
            if defense_date:
                try:
                    d = datetime.date.fromisoformat(defense_date)
                    if d < datetime.date.today():
                        print(f"{E(':warning:')} Defense date must be today or in the future. Given: {defense_date}")
                        return
                except Exception:
                    print(f"{E(':warning:')} Invalid defense date format. Use YYYY-MM-DD.")
                    return
            request["status"] = "Approved"
            request["defense_date"] = defense_date
            request["internal_reviewer"] = internal_reviewer
            request["external_reviewer"] = external_reviewer
            send_email(internal_user["email"], "Thesis Review Assignment", f"You have been assigned as an internal reviewer for thesis: {request['title']}.")
            send_email(external_user["email"], "Thesis Review Assignment", f"You have been assigned as an external reviewer for thesis: {request['title']}.")
        else:
            request["status"] = "Rejected"
        self.save_data()
        print(f"{E(':check_mark_button:')} Defense request {action}d.")

    def view_upcoming_reviews(self, professor_id: str) -> None:
        reviews = [r for r in self.defense_requests if r["status"] == "Approved" and (r["internal_reviewer"] == professor_id or r["external_reviewer"] == professor_id)]
        if not reviews:
            print(f"{E(':clipboard:')} No upcoming reviews found.")
            return
        rows = []
        for req in reviews:
            student = next((u for u in self.users if u["user_id"] == req["student_id"]), None)
            rows.append([req['request_id'], req['title'], student['name'], req.get('defense_date', 'N/A')])
        print_table(["Request ID", "Title", "Student", "Defense Date"], rows)

    def view_schedule(self, professor_id: str) -> None:
        supervised = [r for r in self.defense_requests if r["course_id"] in [c["course_id"] for c in self.courses if c["professor_id"] == professor_id] and r["status"] == "Approved"]
        reviews = [r for r in self.defense_requests if r["status"] == "Approved" and (r["internal_reviewer"] == professor_id or r["external_reviewer"] == professor_id)]
        if not supervised and not reviews:
            print(f"{E(':calendar:')} No scheduled defenses or reviews.")
            return
        if supervised:
            rows = []
            for req in supervised:
                student = next((u for u in self.users if u["user_id"] == req["student_id"]), None)
                rows.append([req['request_id'], req['title'], student['name'], req.get('defense_date', 'N/A')])
            print("Supervised Defenses:")
            print_table(["ID", "Title", "Student", "Date"], rows)
        if reviews:
            rows = []
            for req in reviews:
                student = next((u for u in self.users if u["user_id"] == req["student_id"]), None)
                rows.append([req['request_id'], req['title'], student['name'], req.get('defense_date', 'N/A')])
            print("Reviews:")
            print_table(["ID", "Title", "Student", "Date"], rows)

    def get_professor_for_course(self, course_id: str) -> Optional[str]:
        course = next((c for c in self.courses if c["course_id"] == course_id), None)
        return course["professor_id"] if course else None

    # Scoring
    def get_scoreable_requests_for_prof(self, professor_id: str) -> List[dict]:
        return [r for r in self.defense_requests if r["status"] == "Approved" and (
            r.get('internal_reviewer') == professor_id or
            r.get('external_reviewer') == professor_id or
            self.get_professor_for_course(r['course_id']) == professor_id
        )]

    def submit_score(self, professor_id: str, request_id: str, score: float, attendees: List[str] = None, result: str = None) -> None:
        request = next((r for r in self.defense_requests if r["request_id"] == request_id), None)
        if not request:
            print(f"{E(':warning:')} Defense request not found.")
            return
        supervisor_id = self.get_professor_for_course(request['course_id'])
        if professor_id == supervisor_id:
            role = 'supervisor'
        elif professor_id == request.get("internal_reviewer"):
            role = 'internal'
        elif professor_id == request.get("external_reviewer"):
            role = 'external'
        else:
            print(f"{E(':warning:')} Not authorized to score this defense.")
            return
        if not validate_grade(score):
            print(f"{E(':warning:')} Invalid score. Must be between 0 and 20.")
            return
        # Enforce: supervisor must wait for both reviewers' scores
        if role == 'supervisor':
            internal_score = request['scores'].get('internal')
            external_score = request['scores'].get('external')
            if internal_score is None or external_score is None:
                print(f"{E(':warning:')} Supervisor cannot submit score until both reviewers have submitted their scores.")
                print(f"  Internal reviewer score: {internal_score if internal_score is not None else 'Not entered'}")
                print(f"  External reviewer score: {external_score if external_score is not None else 'Not entered'}")
                return
        request["scores"][role] = float(score)
        if role == 'supervisor' and attendees:
            request["attendees"] = attendees
        if role == 'supervisor' and result:
            request["result"] = result
        # finalize when all scores + result present
        if all(s is not None for s in request["scores"].values()) and request.get("result") is not None:
            final_grade = sum(request["scores"].values()) / 3
            request["final_grade"] = final_grade
            thesis = {
                "thesis_id": f"thesis_{len(self.completed_theses) + 1}",
                "student_id": request["student_id"],
                "course_id": request["course_id"],
                "title": request["title"],
                "abstract": request["abstract"],
                "keywords": request["keywords"],
                "pdf_path": request["pdf_path"],
                "cover_page_path": request["cover_page_path"],
                "last_page_path": request["last_page_path"],
                "year": next(c["year"] for c in self.courses if c["course_id"] == request["course_id"]),
                "semester": next(c["semester"] for c in self.courses if c["course_id"] == request["course_id"]),
                "professor_id": supervisor_id,
                "internal_reviewer": request["internal_reviewer"],
                "external_reviewer": request["external_reviewer"],
                "attendees": request["attendees"],
                "final_grade": final_grade,
                "result": request["result"],
            }
            self.completed_theses.append(thesis)
            # remove the defense request and its original thesis request
            self.defense_requests = [r for r in self.defense_requests if r["request_id"] != request_id]
            self.thesis_requests = [r for r in self.thesis_requests if not (r["student_id"] == request["student_id"] and r["course_id"] == request["course_id"])]
            course = next((c for c in self.courses if c["course_id"] == request["course_id"]), None)
            if course:
                course["capacity"] += 1
        self.save_data()
        print(f"{E(':check_mark_button:')} Score submitted.")

# --- CLI loop

def main():
    system = ThesisManagementSystem()

    while True:
        print("=== Thesis Management System ===")
        main_choice = prompt_numbered_choice(["Login as Student", "Login as Professor", "Exit"], header="Main menu:", allow_back=False)
        if main_choice == 2:
            print("Exiting system.")
            break

        user_id = input("Enter user ID: ")
        password = input("Enter password: ")
        role = "Student" if main_choice == 0 else "Professor"
        user = system.login(user_id, password, role)
        if not user:
            print(f"{E(':warning:')} Invalid credentials.")
            continue

        if role == "Student":
            while True:
                print(f"=== Student Menu (Welcome, {user['name']}) ===")
                student_choice = prompt_numbered_choice([
                    "Request Thesis",
                    "View Thesis Request Status",
                    "Submit Defense Request",
                    "View Defense Request Status",
                    "View Defense Result",
                    "Search Theses",
                    "Change Password",
                    "Logout",
                ], header="Student options:", allow_back=False)
                if student_choice == 7:
                    print("Logging out.")
                    break
                if student_choice == 0:
                    selected_course_id = system.choose_course_with_capacity()
                    if selected_course_id:
                        system.request_thesis(user['user_id'], selected_course_id)
                elif student_choice == 1:
                    system.view_thesis_request_status(user['user_id'])
                elif student_choice == 2:
                    selected_course_id = system.choose_approved_thesis_for_student(user['user_id'])
                    if selected_course_id and system.can_submit_defense(user['user_id'], selected_course_id):
                        title = input("Enter thesis title: ")
                        abstract = input("Enter abstract: ")
                        keywords = input("Enter keywords (comma-separated): ").split(",")
                        pdf_file = input("Enter PDF file path: ")
                        cover_page = input("Enter cover page path: ")
                        last_page = input("Enter last page path: ")
                        confirm = prompt_numbered_choice(["Submit defense request", "Cancel"], header="Ready to submit defence request?", allow_back=False)
                        if confirm == 0:
                            system.submit_defense_request(user['user_id'], selected_course_id, title, abstract, keywords, pdf_file, cover_page, last_page)
                elif student_choice == 3:
                    system.view_defense_request_status(user['user_id'])
                elif student_choice == 4:
                    system.view_defense_result(user['user_id'])
                elif student_choice == 5:
                    search_options = ["title", "professor", "keywords", "author", "year", "reviewers"]
                    s_idx = prompt_numbered_choice(search_options, header="Search by:", allow_back=True)
                    if s_idx is not None:
                        search_by = search_options[s_idx]
                        query = input("Enter search query: ")
                        system.search_theses(query, search_by)
                elif student_choice == 6:
                    new_password = input("Enter new password: ")
                    system.change_password(user['user_id'], new_password)

        else:  # Professor
            while True:
                print(f"=== Professor Menu (Welcome, {user['name']}) ===")
                prof_choice = prompt_numbered_choice([
                    "View Thesis Requests",
                    "View Defense Requests",
                    "View Upcoming Reviews",
                    "View Schedule",
                    "Submit Score",
                    "Search Theses",
                    "Change Password",
                    "Logout",
                ], header="Professor options:", allow_back=False)
                if prof_choice == 7:
                    print("Logging out.")
                    break
                if prof_choice == 0:
                    selected = system.view_thesis_requests(user['user_id'])
                    if selected:
                        req = selected[0]
                        action_idx = prompt_numbered_choice(["Approve", "Reject"], header=f"Request {req['request_id']} action:", allow_back=False)
                        if action_idx is not None:
                            action = "approve" if action_idx == 0 else "reject"
                            system.approve_thesis_request(user['user_id'], req['request_id'], action)
                elif prof_choice == 1:
                    selected = system.view_defense_requests(user['user_id'])
                    if selected:
                        req = selected[0]
                        detail_choice = prompt_numbered_choice(["View Details", "Skip"], header=f"View details for defense request {req['request_id']}?", allow_back=False)
                        if detail_choice == 0:
                            system.view_defense_details(req)
                            # allow opening the PDF
                            open_choice = prompt_numbered_choice(["Open PDF file", "Skip"], header="Open the uploaded PDF?", allow_back=True)
                            if open_choice == 0:
                                system.open_file(req.get('pdf_path'))
                        action_idx = prompt_numbered_choice(["Approve", "Reject"], header=f"Defense request {req['request_id']} action:", allow_back=False)
                        if action_idx is not None:
                            if action_idx == 0:
                                defense_date = input("Enter defense date (YYYY-MM-DD): ")
                                profs_internal = system._list_professors(exclude_ids=[user['user_id']])
                                prof_options_internal = [f"{p['user_id']} - {p['name']}" for p in profs_internal]
                                int_idx = prompt_numbered_choice(prof_options_internal, header="Choose internal reviewer:", allow_back=True)
                                if int_idx is not None:
                                    internal_reviewer = profs_internal[int_idx]['user_id']
                                    profs_external = system._list_professors(exclude_ids=[user['user_id'], internal_reviewer])
                                    prof_options_external = [f"{p['user_id']} - {p['name']}" for p in profs_external]
                                    ext_idx = prompt_numbered_choice(prof_options_external, header="Choose external reviewer:", allow_back=True)
                                    if ext_idx is not None:
                                        external_reviewer = profs_external[ext_idx]['user_id']
                                        system.manage_defense_request(user['user_id'], req['request_id'], "approve", defense_date, internal_reviewer, external_reviewer)
                            else:
                                system.manage_defense_request(user['user_id'], req['request_id'], "reject")
                elif prof_choice == 2:
                    system.view_upcoming_reviews(user['user_id'])
                elif prof_choice == 3:
                    system.view_schedule(user['user_id'])
                elif prof_choice == 4:
                    requests = system.get_scoreable_requests_for_prof(user['user_id'])
                    if not requests:
                        print(f"{E(':clipboard:')} No defenses available to score.")
                        continue
                    opts = []
                    for r in requests:
                        student = next((u for u in system.users if u['user_id'] == r['student_id']), None)
                        opts.append(f"{r['request_id']} - {student['name']} - {r['title']}")
                    idx = prompt_numbered_choice(opts, header="Select defense to score:", allow_back=True)
                    if idx is not None:
                        req = requests[idx]
                        # Show current reviewer scores (supervisor must wait until both exist)
                        print("--- Current Scores ---")
                        print(f"Internal Reviewer: {req['scores'].get('internal') or 'Not entered'}")
                        print(f"External Reviewer: {req['scores'].get('external') or 'Not entered'}")
                        score_input = input("Enter score (0-20): ")
                        try:
                            score = float(score_input)
                        except ValueError:
                            print(f"{E(':warning:')} Invalid numeric score.")
                            continue
                        attendees = None
                        result = None
                        supervisor_id = system.get_professor_for_course(req['course_id'])
                        if user['user_id'] == supervisor_id:
                            attendees = input("Enter attendees (comma-separated): ").split(",")
                            result_idx = prompt_numbered_choice(["Approved", "Re-defense"], header="Result:", allow_back=False)
                            if result_idx is not None:
                                result = "Approved" if result_idx == 0 else "Re-defense"
                        system.submit_score(user['user_id'], req['request_id'], score, attendees, result)
                elif prof_choice == 5:
                    search_options = ["title", "professor", "keywords", "author", "year", "reviewers"]
                    s_idx = prompt_numbered_choice(search_options, header="Search by:", allow_back=True)
                    if s_idx is not None:
                        search_by = search_options[s_idx]
                        query = input("Enter search query: ")
                        system.search_theses(query, search_by)
                elif prof_choice == 6:
                    new_password = input("Enter new password: ")
                    system.change_password(user['user_id'], new_password)



if __name__ == "__main__":
    main()