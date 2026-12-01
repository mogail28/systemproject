from datetime import date
import streamlit as st
import db

st.set_page_config(page_title="ECU Library Management System", layout="wide")
db.init_db()

st.title("ECU Faculty Library Management System")

# Quick summary stats
books = db.get_books()
students = db.get_students()
active_loans = db.get_loans(active_only=True)
overdue_count = sum(1 for l in active_loans if date.fromisoformat(l["due_date"]) < date.today())

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Books", len(books))
c2.metric("Registered Students", len(students))
c3.metric("Active Loans", len(active_loans))
c4.metric("Overdue Books", overdue_count)

st.divider()

page = st.sidebar.radio(
    "Navigation",
    ["Search Books", "Borrow & Return", "Manage Books", "Students"],
)

# 1. Search Books (Student & Librarian)
if page == "Search Books":
    st.subheader("Search Books")
    query = st.text_input("Search by title or author", placeholder="e.g. Algorithms, Cormen...")
    results = db.get_books(query)

    if results:
        for b in results:
            b["status"] = "Available" if b["available_copies"] > 0 else "Out of Stock"
        st.dataframe(results, use_container_width=True, hide_index=True)
    else:
        st.info("No books matched your search.")

# 2. Borrow & Return
elif page == "Borrow & Return":
    tab_borrow, tab_return, tab_history = st.tabs(["Borrow a Book", "Return a Book", "Loan History"])

    with tab_borrow:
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
                days = st.number_input("Borrow Duration (days)", min_value=1, max_value=30, value=7)

                if st.form_submit_button("Confirm Borrow"):
                    ok, msg = db.borrow_book(book_choice["id"], student_choice["student_id"], int(days))
                    if ok:
                        st.success(msg)
                        st.rerun()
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
                    format_func=lambda l: f"#{l['id']} - {l['book_title']} ({l['student_name']}) | Due: {l['due_date']}",
                )
                # Keeping return date editable makes it easy to demo late fines
                return_dt = st.date_input("Return Date", value=date.today())
                fine_rate = st.number_input("Fine per Late Day (EGP)", min_value=1, value=5)

                if st.form_submit_button("Mark as Returned"):
                    ok, msg = db.return_book(loan_choice["id"], return_dt, fine_rate)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

    with tab_history:
        all_loans = db.get_loans(active_only=False)
        if all_loans:
            st.dataframe(all_loans, use_container_width=True, hide_index=True)
        else:
            st.info("No loan records yet.")

# 3. Manage Books (Librarian)
elif page == "Manage Books":
    tab_add, tab_edit = st.tabs(["Add Book", "Update / Delete Book"])

    with tab_add:
        with st.form("add_book_form", clear_on_submit=True):
            title = st.text_input("Book Title")
            author = st.text_input("Author")
            isbn = st.text_input("ISBN (optional)")
            copies = st.number_input("Number of Copies", min_value=1, value=1)

            if st.form_submit_button("Add Book"):
                if title.strip() and author.strip():
                    db.add_book(title, author, isbn, int(copies))
                    st.success("Book added successfully.")
                    st.rerun()
                else:
                    st.error("Title and Author are required.")

    with tab_edit:
        if not books:
            st.info("No books in the library yet.")
        else:
            selected = st.selectbox(
                "Select Book",
                books,
                format_func=lambda b: f"{b['title']} - {b['author']}",
            )
            with st.form("edit_book_form"):
                new_title = st.text_input("Title", value=selected["title"])
                new_author = st.text_input("Author", value=selected["author"])
                new_isbn = st.text_input("ISBN", value=selected["isbn"] or "")
                new_total = st.number_input("Total Copies", min_value=1, value=selected["total_copies"])

                col1, col2 = st.columns(2)
                save_btn = col1.form_submit_button("Save Changes")
                del_btn = col2.form_submit_button("Delete Book")

                if save_btn:
                    ok, msg = db.update_book(selected["id"], new_title, new_author, new_isbn, int(new_total))
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()

                if del_btn:
                    ok, msg = db.delete_book(selected["id"])
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()

# 4. Students
elif page == "Students":
    st.subheader("Register Student")
    with st.form("add_student_form", clear_on_submit=True):
        s_id = st.text_input("Student ID", placeholder="e.g. 692500802")
        name = st.text_input("Full Name")
        email = st.text_input("University Email (optional)")

        if st.form_submit_button("Register"):
            if s_id.strip() and name.strip():
                ok, msg = db.add_student(s_id, name, email)
                (st.success if ok else st.error)(msg)
                if ok:
                    st.rerun()
            else:
                st.error("Student ID and Name are required.")

    st.subheader("Registered Students")
    if students:
        st.dataframe(students, use_container_width=True, hide_index=True)
    else:
        st.info("No students registered yet.")