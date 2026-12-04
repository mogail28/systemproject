import csv
import io
import sqlite3
from datetime import date, timedelta

DB_NAME = "library.db"
FINE_PER_DAY = 5
MAX_BOOKS_PER_STUDENT = 2
LOAN_DAYS = 7


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    # D1: Books
    cur.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            isbn TEXT UNIQUE,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            category TEXT DEFAULT 'General',
            edition TEXT DEFAULT '1st',
            total_copies INTEGER NOT NULL,
            available_copies INTEGER NOT NULL
        )
    """)

    # D2: Students
    cur.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            faculty TEXT DEFAULT 'FCIS',
            academic_year TEXT DEFAULT '2nd',
            email TEXT,
            phone TEXT,
            status TEXT DEFAULT 'Active'
        )
    """)

    # D3: Borrowing Transactions
    cur.execute("""
        CREATE TABLE IF NOT EXISTS loans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            student_id TEXT NOT NULL,
            borrow_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            return_date TEXT,
            status TEXT DEFAULT 'Borrowed',
            FOREIGN KEY (book_id) REFERENCES books(id),
            FOREIGN KEY (student_id) REFERENCES students(student_id)
        )
    """)

    # D4: Fines
    cur.execute("""
        CREATE TABLE IF NOT EXISTS fines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_id INTEGER NOT NULL,
            student_id TEXT NOT NULL,
            days_overdue INTEGER NOT NULL,
            fine_amount REAL NOT NULL,
            payment_status TEXT DEFAULT 'Unpaid',
            created_date TEXT NOT NULL,
            FOREIGN KEY (loan_id) REFERENCES loans(id),
            FOREIGN KEY (student_id) REFERENCES students(student_id)
        )
    """)

    if cur.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 0:
        sample_books = [
            ("978-1119496489", "Systems Analysis and Design", "Dennis, Wixom & Roth", "Information Systems", "5th", 5, 5),
            ("978-0262046305", "Introduction to Algorithms", "Thomas H. Cormen", "Computer Science", "4th", 3, 3),
            ("978-0134997193", "Computer Organization and Architecture", "William Stallings", "Computer Architecture", "11th", 4, 4),
            ("978-0132350884", "Clean Code", "Robert C. Martin", "Software Engineering", "1st", 2, 2),
        ]
        cur.executemany(
            """INSERT INTO books (isbn, title, author, category, edition, total_copies, available_copies)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            sample_books,
        )

    if cur.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
        sample_students = [
            ("692500803", "Mahmoud Hashem", "FCIS", "2nd", "mahmoud@ecu.edu.eg", "01000000001", "Active"),
            ("692500925", "Ziad Hossam", "FCIS", "2nd", "ziad@ecu.edu.eg", "01000000002", "Active"),
            ("692500802", "Mohamed Waleed", "FCIS", "2nd", "mohamed@ecu.edu.eg", "01000000003", "Active"),
        ]
        cur.executemany(
            """INSERT INTO students (student_id, name, faculty, academic_year, email, phone, status)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            sample_students,
        )

    conn.commit()
    conn.close()


def get_books(search="", category="All"):
    conn = get_connection()
    query = "SELECT * FROM books WHERE 1=1"
    params = []

    if search.strip():
        q = f"%{search.strip()}%"
        query += " AND (title LIKE ? OR author LIKE ? OR isbn LIKE ? OR category LIKE ?)"
        params.extend([q, q, q, q])

    if category and category != "All":
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY id DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_categories():
    conn = get_connection()
    rows = conn.execute("SELECT DISTINCT category FROM books ORDER BY category").fetchall()
    conn.close()
    return [r["category"] for r in rows if r["category"]]


def add_book(isbn, title, author, category, edition, copies):
    conn = get_connection()
    isbn_val = isbn.strip() or None
    try:
        conn.execute(
            """INSERT INTO books (isbn, title, author, category, edition, total_copies, available_copies)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (isbn_val, title.strip(), author.strip(), category.strip() or "General", edition.strip() or "1st", copies, copies),
        )
        conn.commit()
        return True, "Book added successfully."
    except sqlite3.IntegrityError:
        return False, "A book with this ISBN already exists. Use 'Update Book' to add more copies."
    finally:
        conn.close()


def update_book(book_id, isbn, title, author, category, edition, new_total):
    conn = get_connection()
    book = conn.execute("SELECT total_copies, available_copies FROM books WHERE id = ?", (book_id,)).fetchone()
    if not book:
        conn.close()
        return False, "Book not found."

    borrowed = book["total_copies"] - book["available_copies"]
    if new_total < borrowed:
        conn.close()
        return False, f"Cannot set total copies less than currently borrowed copies ({borrowed})."

    new_available = new_total - borrowed
    try:
        conn.execute(
            """UPDATE books
               SET isbn = ?, title = ?, author = ?, category = ?, edition = ?, total_copies = ?, available_copies = ?
               WHERE id = ?""",
            (isbn.strip() or None, title.strip(), author.strip(), category.strip(), edition.strip(), new_total, new_available, book_id),
        )
        conn.commit()
        return True, "Book updated successfully."
    except sqlite3.IntegrityError:
        return False, "Another book already uses this ISBN."
    finally:
        conn.close()


def delete_book(book_id):
    conn = get_connection()
    try:
        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        conn.commit()
        return True, "Book deleted."
    except sqlite3.IntegrityError:
        return False, "Cannot delete this book because it has borrowing records."
    finally:
        conn.close()


def get_students():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM students ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_student(student_id, name, faculty="FCIS", academic_year="2nd", email="", phone=""):
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO students (student_id, name, faculty, academic_year, email, phone, status)
               VALUES (?, ?, ?, ?, ?, ?, 'Active')""",
            (student_id.strip(), name.strip(), faculty.strip(), academic_year.strip(), email.strip(), phone.strip()),
        )
        conn.commit()
        return True, "Student registered successfully."
    except sqlite3.IntegrityError:
        return False, "A student with this ID is already registered."
    finally:
        conn.close()


def import_students_csv(file_bytes):
    try:
        text = file_bytes.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
    except Exception:
        return False, "Could not read CSV file. Make sure it is a valid UTF-8 CSV."

    required = {"student_id", "name"}
    if not reader.fieldnames or not required.issubset({h.strip().lower() for h in reader.fieldnames}):
        return False, "CSV must contain at least 'student_id' and 'name' columns."

    conn = get_connection()
    added, skipped = 0, 0
    for row in reader:
        clean = {k.strip().lower(): (v.strip() if v else "") for k, v in row.items() if k}
        s_id = clean.get("student_id", "")
        name = clean.get("name", "")
        if not s_id or not name:
            skipped += 1
            continue
        try:
            conn.execute(
                """INSERT INTO students (student_id, name, faculty, academic_year, email, phone, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'Active')""",
                (
                    s_id,
                    name,
                    clean.get("faculty", "FCIS") or "FCIS",
                    clean.get("academic_year", "1st") or "1st",
                    clean.get("email", ""),
                    clean.get("phone", ""),
                ),
            )
            added += 1
        except sqlite3.IntegrityError:
            skipped += 1

    conn.commit()
    conn.close()
    return True, f"Import complete: {added} added, {skipped} skipped (duplicates or empty rows)."


def borrow_book(book_id, student_id, days=LOAN_DAYS):
    conn = get_connection()

    student = conn.execute("SELECT status, name FROM students WHERE student_id = ?", (student_id,)).fetchone()
    if not student:
        conn.close()
        return False, "Student not found.", None
    if student["status"] != "Active":
        conn.close()
        return False, "Student account is not active.", None

    unpaid = conn.execute(
        "SELECT COALESCE(SUM(fine_amount), 0) FROM fines WHERE student_id = ? AND payment_status = 'Unpaid'",
        (student_id,),
    ).fetchone()[0]
    if unpaid > 0:
        conn.close()
        return False, f"Cannot borrow: student has {unpaid:.0f} EGP in unpaid fines.", None

    active_count = conn.execute(
        "SELECT COUNT(*) FROM loans WHERE student_id = ? AND status = 'Borrowed'",
        (student_id,),
    ).fetchone()[0]
    if active_count >= MAX_BOOKS_PER_STUDENT:
        conn.close()
        return False, f"Borrowing limit reached (max {MAX_BOOKS_PER_STUDENT} active books per student).", None

    book = conn.execute("SELECT title, available_copies FROM books WHERE id = ?", (book_id,)).fetchone()
    if not book or book["available_copies"] <= 0:
        conn.close()
        return False, "No available copies for this book.", None

    today = date.today()
    due = today + timedelta(days=days)

    cur = conn.execute(
        "INSERT INTO loans (book_id, student_id, borrow_date, due_date, status) VALUES (?, ?, ?, ?, 'Borrowed')",
        (book_id, student_id, today.isoformat(), due.isoformat()),
    )
    loan_id = cur.lastrowid
    conn.execute("UPDATE books SET available_copies = available_copies - 1 WHERE id = ?", (book_id,))
    conn.commit()
    conn.close()

    receipt = {
        "Transaction ID": f"TX-{loan_id}",
        "Student": f"{student['name']} ({student_id})",
        "Book": book["title"],
        "Borrow Date": today.isoformat(),
        "Due Date": due.isoformat(),
    }
    return True, "Book issued successfully.", receipt


def get_loans(active_only=True):
    conn = get_connection()
    query = """
        SELECT l.id, b.title AS book_title, s.student_id, s.name AS student_name,
               l.borrow_date, l.due_date, l.return_date, l.status
        FROM loans l
        JOIN books b ON l.book_id = b.id
        JOIN students s ON l.student_id = s.student_id
    """
    if active_only:
        query += " WHERE l.status = 'Borrowed'"
    query += " ORDER BY l.id DESC"
    rows = conn.execute(query).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def return_book(loan_id, return_dt=None, payment_status="Paid"):
    conn = get_connection()
    loan = conn.execute(
        "SELECT book_id, student_id, due_date, status FROM loans WHERE id = ?", (loan_id,)
    ).fetchone()
    if not loan or loan["status"] != "Borrowed":
        conn.close()
        return False, "Active loan record not found."

    actual_return = return_dt or date.today()
    due_dt = date.fromisoformat(loan["due_date"])
    late_days = max(0, (actual_return - due_dt).days)
    fine_amount = late_days * FINE_PER_DAY

    conn.execute(
        "UPDATE loans SET return_date = ?, status = 'Returned' WHERE id = ?",
        (actual_return.isoformat(), loan_id),
    )
    conn.execute("UPDATE books SET available_copies = available_copies + 1 WHERE id = ?", (loan["book_id"],))

    if fine_amount > 0:
        conn.execute(
            """INSERT INTO fines (loan_id, student_id, days_overdue, fine_amount, payment_status, created_date)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (loan_id, loan["student_id"], late_days, fine_amount, payment_status, actual_return.isoformat()),
        )

    conn.commit()
    conn.close()

    if fine_amount > 0:
        return True, f"Book returned ({late_days} days late). Fine: {fine_amount} EGP ({payment_status})."
    return True, "Book returned on time. No fine."


def get_fines(unpaid_only=False):
    conn = get_connection()
    query = """
        SELECT f.id, f.loan_id, f.student_id, s.name AS student_name, b.title AS book_title,
               f.days_overdue, f.fine_amount, f.payment_status, f.created_date
        FROM fines f
        JOIN students s ON f.student_id = s.student_id
        JOIN loans l ON f.loan_id = l.id
        JOIN books b ON l.book_id = b.id
    """
    if unpaid_only:
        query += " WHERE f.payment_status = 'Unpaid'"
    query += " ORDER BY f.id DESC"
    rows = conn.execute(query).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_fine_paid(fine_id):
    conn = get_connection()
    conn.execute("UPDATE fines SET payment_status = 'Paid' WHERE id = ?", (fine_id,))
    conn.commit()
    conn.close()
