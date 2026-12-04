import csv
import io
from datetime import date
import streamlit as st
import db

st.set_page_config(page_title="ECU Library Management System", layout="wide")
db.init_db()

LIBRARIAN_USER = "admin"
LIBRARIAN_PASS = "1234"

if "is_librarian" not in st.session_state:
    st.session_state.is_librarian = False


def to_csv(rows):
    if not rows:
        return ""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


st.sidebar.title("ECU Library")

if st.session_state.is_librarian:
    st.sidebar.success("Logged in as: Librarian")
    if st.sidebar.button("Logout", use_container_width=True):
        st.session_state.is_librarian = False
        st.rerun()
    nav_options = ["Search Books", "Borrow & Return", "Manage Books", "Students", "Reports"]
else:
    st.sidebar.info("Mode: Student (Read-Only)")
    with st.sidebar.expander("Librarian Login"):
        u = st.text_input("Username", placeholder="admin")
        p = st.text_input("Password", type="password", placeholder="1234")
        if st.button("Login", use_container_width=True):
            if u == LIBRARIAN_USER and p == LIBRARIAN_PASS:
                st.session_state.is_librarian = True
                st.rerun()
            else:
                st.error("Invalid username or password.")
    nav_options = ["Search Books"]

page = st.sidebar.radio("Navigation", nav_options)

st.title("ECU Faculty Library Management System")

books = db.get_books()
students = db.get_students()
active_loans = db.get_loans(active_only=True)
overdue_loans = [l for l in active_loans if date.fromisoformat(l["due_date"]) < date.today()]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Books", len(books))
c2.metric("Registered Students", len(students))
c3.metric("Active Loans", len(active_loans))
c4.metric("Overdue Books", len(overdue_loans))

st.divider()

if page == "Search Books":
    st.subheader("Search Book Catalog")
    col_search, col_cat = st.columns([3, 1])
    query = col_search.text_input("Search by Title, Author, ISBN, or Category", placeholder="e.g. Algorithms, Cormen, 978...")
    categories = ["All"] + db.get_categories()
    selected_cat = col_cat.selectbox("Category", categories)

    results = db.get_books(query, selected_cat)
    if results:
        for b in results:
            b["status"] = "Available" if b["available_copies"] > 0 else "Checked Out"
        st.dataframe(results, use_container_width=True, hide_index=True)
    else:
        st.info("No matching books found.")

elif page == "Borrow & Return":
    tab_borrow, tab_return, tab_fines = st.tabs(["Issue Book", "Return Book", "Unpaid Fines"])

    with tab_borrow:
        st.caption("Policy: Maximum 2 active books per student for 7 days. Students with unpaid fines cannot borrow.")
        available_books = [b for b in books if b["available_copies"] > 0]
        if not available_books or not students:
            st.warning("Make sure you have registered students and available books first.")
        else:
            with st.form("borrow_form"):
                book_choice = st.selectbox(
                    "Select Book",
                    available_books,
                    format_func=lambda b: f"{b['title']} ({b['available_copies']} available)",
                )
                student_choice = st.selectbox(
                    "Select Student",
                    students,
                    format_func=lambda s: f"{s['name']} ({s['student_id']})",
                )
                days = st.number_input("Borrow Duration (days)", min_value=1, max_value=30, value=db.LOAN_DAYS)

                if st.form_submit_button("Issue Book"):
                    ok, msg, receipt = db.borrow_book(book_choice["id"], student_choice["student_id"], int(days))
                    if ok:
                        st.success(msg)
                        st.json(receipt)
                    else:
                        st.error(msg)

    with tab_return:
        if not active_loans:
            st.info("No active loans right now.")
        else:
            st.dataframe(active_loans, use_container_width=True, hide_index=True)
            with st.form("return_form"):
                loan_choice = st.selectbox(
                    "Select Loan to Return",
                    active_loans,
                    format_func=lambda l: f"TX-{l['id']} | {l['book_title']} - {l['student_name']} (Due: {l['due_date']})",
                )
                return_dt = st.date_input("Return Date", value=date.today())
                pay_status = st.radio("If overdue (5 EGP/day), fine payment status:", ["Paid", "Unpaid"], horizontal=True)

                if st.form_submit_button("Confirm Return"):
                    ok, msg = db.return_book(loan_choice["id"], return_dt, pay_status)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

    with tab_fines:
        unpaid_fines = db.get_fines(unpaid_only=True)
        if not unpaid_fines:
            st.info("No unpaid fines.")
        else:
            st.dataframe(unpaid_fines, use_container_width=True, hide_index=True)
            fine_choice = st.selectbox(
                "Select Fine to Mark as Paid",
                unpaid_fines,
                format_func=lambda f: f"Fine #{f['id']} - {f['student_name']} ({f['fine_amount']:.0f} EGP)",
            )
            if st.button("Mark Fine as Paid"):
                db.mark_fine_paid(fine_choice["id"])
                st.success("Fine cleared. Student can now borrow books again.")
                st.rerun()

elif page == "Manage Books":
    tab_add, tab_edit = st.tabs(["Add Book", "Update / Delete Book"])

    with tab_add:
        with st.form("add_book_form", clear_on_submit=True):
            title = st.text_input("Book Title*")
            author = st.text_input("Author*")
            c_isbn, c_cat, c_ed = st.columns(3)
            isbn = c_isbn.text_input("ISBN")
            category = c_cat.text_input("Category", value="Computer Science")
            edition = c_ed.text_input("Edition", value="1st")
            copies = st.number_input("Total Copies", min_value=1, value=1)

            if st.form_submit_button("Add Book"):
                if title.strip() and author.strip():
                    ok, msg = db.add_book(isbn, title, author, category, edition, int(copies))
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()
                else:
                    st.error("Title and Author are required.")

    with tab_edit:
        if not books:
            st.info("No books in the library yet.")
        else:
            selected = st.selectbox("Select Book", books, format_func=lambda b: f"{b['title']} - {b['author']}")
            with st.form("edit_book_form"):
                new_title = st.text_input("Title", value=selected["title"])
                new_author = st.text_input("Author", value=selected["author"])
                c_isbn, c_cat, c_ed = st.columns(3)
                new_isbn = c_isbn.text_input("ISBN", value=selected["isbn"] or "")
                new_cat = c_cat.text_input("Category", value=selected["category"] or "")
                new_ed = c_ed.text_input("Edition", value=selected["edition"] or "")
                new_total = st.number_input("Total Copies", min_value=1, value=selected["total_copies"])

                col1, col2 = st.columns(2)
                save_btn = col1.form_submit_button("Save Changes")
                del_btn = col2.form_submit_button("Delete Book")

                if save_btn:
                    ok, msg = db.update_book(selected["id"], new_isbn, new_title, new_author, new_cat, new_ed, int(new_total))
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()

                if del_btn:
                    ok, msg = db.delete_book(selected["id"])
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()

elif page == "Students":
    tab_reg, tab_csv = st.tabs(["Register Single Student", "Import from CSV"])

    with tab_reg:
        with st.form("add_student_form", clear_on_submit=True):
            c_id, c_name = st.columns(2)
            s_id = c_id.text_input("Student ID*", placeholder="e.g. 692500823")
            name = c_name.text_input("Full Name*")
            c_fac, c_yr = st.columns(2)
            faculty = c_fac.text_input("Faculty", value="FCIS")
            year = c_yr.selectbox("Academic Year", ["1st", "2nd", "3rd", "4th"], index=1)
            c_em, c_ph = st.columns(2)
            email = c_em.text_input("University Email")
            phone = c_ph.text_input("Phone Number")

            if st.form_submit_button("Register Student"):
                if s_id.strip() and name.strip():
                    ok, msg = db.add_student(s_id, name, faculty, year, email, phone)
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()
                else:
                    st.error("Student ID and Name are required.")

    with tab_csv:
        st.caption("Upload a CSV exported from the University Student Database with columns: `student_id, name, faculty, academic_year, email, phone`")
        uploaded = st.file_uploader("Choose CSV file", type=["csv"])
        if uploaded is not None and st.button("Import Students"):
            ok, msg = db.import_students_csv(uploaded.getvalue())
            (st.success if ok else st.error)(msg)
            if ok:
                st.rerun()

    st.subheader("Registered Students")
    if students:
        st.dataframe(students, use_container_width=True, hide_index=True)
    else:
        st.info("No students registered yet.")

elif page == "Reports":
    st.subheader("Library Summary Reports")
    report_type = st.selectbox("Select Report Type", ["Borrowed Books (All Loans)", "Overdue Books", "Fines Summary"])

    if report_type == "Borrowed Books (All Loans)":
        data = db.get_loans(active_only=False)
        filename = "borrowed_books_report.csv"
    elif report_type == "Overdue Books":
        data = overdue_loans
        filename = "overdue_books_report.csv"
    else:
        data = db.get_fines(unpaid_only=False)
        total_paid = sum(f["fine_amount"] for f in data if f["payment_status"] == "Paid")
        total_unpaid = sum(f["fine_amount"] for f in data if f["payment_status"] == "Unpaid")
        m1, m2 = st.columns(2)
        m1.metric("Total Collected Fines", f"{total_paid:.0f} EGP")
        m2.metric("Total Unpaid Fines", f"{total_unpaid:.0f} EGP")
        filename = "fines_report.csv"

    if data:
        st.dataframe(data, use_container_width=True, hide_index=True)
        st.download_button(
            label="Export Report as CSV",
            data=to_csv(data),
            file_name=filename,
            mime="text/csv",
        )
    else:
        st.info("No records found for this report.")
