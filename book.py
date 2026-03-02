import os
import time
from flask import flash
from werkzeug.utils import secure_filename


def save_book(form, files, mysql, upload_folder):

    # =========================
    # Get Form Data
    # =========================
    book_id = form.get("book_id")
    book_name = form.get("book_name")
    author_name = form.get("author_name")
    publish_year = form.get("publish_year")
    total_pages = form.get("total_pages")
    language = form.get("language")
    category = form.get("category")
    description = form.get("description")

    # =========================
    # Basic Validation
    # =========================
    if not book_id:
        flash("Book ID is required")
        return False

    if not total_pages:
        flash("Total pages is required")
        return False

    # =========================
    # Database Cursor
    # =========================
    cur = mysql.connection.cursor()

    # =========================
    # Check Duplicate Book ID
    # =========================
    cur.execute("SELECT * FROM books WHERE book_id=%s", (book_id,))
    existing = cur.fetchone()

    if existing:
        flash("Book ID already exists")
        cur.close()
        return False

    # =========================
    # Get Files
    # =========================
    cover_file = files.get("cover_image")
    pdf_file = files.get("book_pdf")

    if not cover_file or cover_file.filename == "":
        flash("Cover image is required")
        cur.close()
        return False

    if not pdf_file or pdf_file.filename == "":
        flash("PDF file is required")
        cur.close()
        return False

    if not pdf_file.filename.lower().endswith(".pdf"):
        flash("Only PDF files are allowed")
        cur.close()
        return False

    # =========================
    # Create Upload Folders
    # =========================
    cover_folder = os.path.join(upload_folder, "covers")
    pdf_folder = os.path.join(upload_folder, "pdfs")

    os.makedirs(cover_folder, exist_ok=True)
    os.makedirs(pdf_folder, exist_ok=True)

    # =========================
    # Secure Filenames
    # =========================
    timestamp = str(int(time.time()))

    cover_filename = timestamp + "_" + secure_filename(cover_file.filename)
    pdf_filename = timestamp + "_" + secure_filename(pdf_file.filename)

    cover_path = os.path.join(cover_folder, cover_filename)
    pdf_path = os.path.join(pdf_folder, pdf_filename)

    try:
        # =========================
        # Save Files
        # =========================
        cover_file.save(cover_path)
        pdf_file.save(pdf_path)

        # =========================
        # Insert into Database
        # =========================
        cur.execute("""
            INSERT INTO books 
            (book_id, book_name, author_name, publish_year, total_pages,
             language, category, description, cover_page, pdf_path)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            book_id,
            book_name,
            author_name,
            publish_year,
            total_pages,
            language,
            category,
            description,
            cover_filename,
            pdf_filename
        ))

        mysql.connection.commit()

    except Exception as e:
        mysql.connection.rollback()

        # Delete saved files if DB fails
        if os.path.exists(cover_path):
            os.remove(cover_path)

        if os.path.exists(pdf_path):
            os.remove(pdf_path)

        flash("Error uploading book. Please try again.")
        print("Upload Error:", e)

        cur.close()
        return False

    cur.close()
    flash("Book uploaded successfully!")
    return True