import sqlite3
from datetime import date, timedelta

DB_NAME = "library.db"


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            isbn TEXT,
            total_copies INTEGER NOT NULL,
            available_copies INTEGER NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS loans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            student_id TEXT NOT NULL,
            borrow_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            return_date TEXT,
            fine REAL DEFAULT 0,
            FOREIGN KEY (book_id) REFERENCES books(id),
            FOREIGN KEY (student_id) REFERENCES students(student_id)
        )
    """)

    # Sample data on first run so the demo isn't empty
    if cur.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 0:
        sample_books = [
            ("Systems Analysis and Design", "Dennis, Wixom & Roth", "978-1119496489", 5, 5),
            ("Introduction to Algorithms", "Thomas H. Cormen", "978-0262046305", 3, 3),
            ("Computer Organization and Architecture", "William Stallings", "978-0134997193", 4, 4),
            ("Clean Code", "Robert C. Martin", "978-0132350884", 2, 2),
        ]
        cur.executemany(
            "INSERT INTO books (title, author, isbn, total_copies, available_copies) VALUES (?, ?, ?, ?, ?)",
            sample_books,
        )

    if cur.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
        sample_students = [
            ("692500803", "Mahmoud Hashem", "mahmoud@ecu.edu.eg"),
            ("692500925", "Ziad Hossam", "ziad@ecu.edu.eg"),
        ]
        cur.executemany(
            "INSERT INTO students (student_id, name, email) VALUES (?, ?, ?)",
            sample_students,
        )

    conn.commit()
    conn.close()


# --- Books ---
def get_books(search=""):
    conn = get_connection()
    if search.strip():
        q = f"%{search.strip()}%"
        rows = conn.execute(
            "SELECT * FROM books WHERE title LIKE ? OR author LIKE ? ORDER BY id DESC",
            (q, q),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM books ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_book(title, author, isbn, copies):
    conn = get_connection()
    conn.execute(
        "INSERT INTO books (title, author, isbn, total_copies, available_copies) VALUES (?, ?, ?, ?, ?)",
        (title.strip(), author.strip(), isbn.strip(), copies, copies),
    )
    conn.commit()
    conn.close()


def update_book(book_id, title, author, isbn, new_total):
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
    conn.execute(
        "UPDATE books SET title = ?, author = ?, isbn = ?, total_copies = ?, available_copies = ? WHERE id = ?",
        (title.strip(), author.strip(), isbn.strip(), new_total, new_available, book_id),
    )
    conn.commit()
    conn.close()
    return True, "Book updated successfully."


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


# --- Students ---
def get_students():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM students ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_student(student_id, name, email):
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO students (student_id, name, email) VALUES (?, ?, ?)",
            (student_id.strip(), name.strip(), email.strip()),
        )
        conn.commit()
        return True, "Student registered successfully."
    except sqlite3.IntegrityError:
        return False, "A student with this ID is already registered."
    finally:
        conn.close()


# --- Borrowing & Returning ---
def borrow_book(book_id, student_id, days=7):
    conn = get_connection()
    book = conn.execute("SELECT available_copies FROM books WHERE id = ?", (book_id,)).fetchone()
    if not book or book["available_copies"] <= 0:
        conn.close()
        return False, "No available copies for this book."

    today = date.today()
    due = today + timedelta(days=days)

    conn.execute(
        "INSERT INTO loans (book_id, student_id, borrow_date, due_date) VALUES (?, ?, ?, ?)",
        (book_id, student_id, today.isoformat(), due.isoformat()),
    )
    conn.execute(
        "UPDATE books SET available_copies = available_copies - 1 WHERE id = ?",
        (book_id,),
    )
    conn.commit()
    conn.close()
    return True, f"Book borrowed. Due date: {due.isoformat()}"


def get_loans(active_only=True):
    conn = get_connection()
    query = """
        SELECT l.id, b.title AS book_title, s.student_id, s.name AS student_name,
               l.borrow_date, l.due_date, l.return_date, l.fine
        FROM loans l
        JOIN books b ON l.book_id = b.id
        JOIN students s ON l.student_id = s.student_id
    """
    if active_only:
        query += " WHERE l.return_date IS NULL"
    query += " ORDER BY l.id DESC"

    rows = conn.execute(query).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def return_book(loan_id, return_dt=None, fine_per_day=5):
    conn = get_connection()
    loan = conn.execute("SELECT book_id, due_date, return_date FROM loans WHERE id = ?", (loan_id,)).fetchone()
    if not loan or loan["return_date"] is not None:
        conn.close()
        return False, "Loan record not found or already returned."

    actual_return = return_dt or date.today()
    due_dt = date.fromisoformat(loan["due_date"])
    late_days = max(0, (actual_return - due_dt).days)
    fine = late_days * fine_per_day

    conn.execute(
        "UPDATE loans SET return_date = ?, fine = ? WHERE id = ?",
        (actual_return.isoformat(), fine, loan_id),
    )
    conn.execute(
        "UPDATE books SET available_copies = available_copies + 1 WHERE id = ?",
        (loan["book_id"],),
    )
    conn.commit()
    conn.close()

    if fine > 0:
        return True, f"Book returned ({late_days} days late). Fine: {fine} EGP."
    return True, "Book returned on time. No fine."