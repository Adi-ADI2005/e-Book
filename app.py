from flask import Flask, render_template, request, redirect, url_for, session, flash,jsonify,send_file
from flask_mysqldb import MySQL
from dotenv import load_dotenv
from functools import wraps
import os
import MySQLdb.cursors
import requests
from gtts import gTTS
from io import BytesIO
from book import save_book  # upload the book

# ==============================
# Load Environment Variables
# ==============================
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

# Disable proxy 
os.environ["HTTP_PROXY"] = ""
os.environ["HTTPS_PROXY"] = ""
# OLLAMA API 
OLLAMA_URL = "http://localhost:11434/api/generate"


# ==============================
# Upload Folder Configuration
# ==============================
UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# Create static/uploads folder if not exists
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
# ==============================
# MySQL Configuration
# ==============================


app.config["MYSQL_HOST"] = os.getenv("DB_HOST")
app.config["MYSQL_USER"] = os.getenv("DB_USER")
app.config["MYSQL_PASSWORD"] = os.getenv("DB_PASSWORD")
app.config["MYSQL_DB"] = os.getenv("DB_NAME")
app.config["MYSQL_CURSORCLASS"] = "DictCursor"

mysql = MySQL(app)

# ==============================
# LOGIN REQUIRED DECORATOR
# ==============================
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.")
            return redirect(url_for("signin"))
        return f(*args, **kwargs)
    return wrapper

# ==============================
# ROLE REQUIRED DECORATOR
# ==============================
def role_required(role):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if "role" not in session or session["role"] != role:
                flash("Unauthorized Access")
                return redirect(url_for("signin"))
            return f(*args, **kwargs)
        return wrapper
    return decorator

# ==============================
# SIGNUP ROUTE
# ==============================
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        first_name = request.form["first_name"]
        last_name = request.form["last_name"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            flash("Passwords do not match")
            return redirect(url_for("signup"))

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cur.fetchone()

        if user:
            flash("Email already registered")
            return redirect(url_for("signup"))

        cur.execute("""
            INSERT INTO users (first_name, last_name, email, password, role)
            VALUES (%s, %s, %s, %s, %s)
        """, (first_name, last_name, email, password, "user"))

        mysql.connection.commit()
        cur.close()

        flash("Account created successfully!")
        return redirect(url_for("signin"))

    return render_template("signup.html")

# ==============================
# SIGNIN ROUTE
# ==============================
@app.route("/", methods=["GET", "POST"])
@app.route("/signin", methods=["GET", "POST"])
def signin():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cur.fetchone()
        cur.close()

        if user and user["password"] == password:
            session.clear()
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            session["first_name"] = user["first_name"]
            session["last_name"] = user["last_name"]
            session["email"] = user["email"]

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            else:
                return redirect(url_for("user_dashboard"))
        else:
            flash("Invalid email or password")
            return redirect(url_for("signin"))

    return render_template("signin.html")

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        confirm_password = request.form.get("confirm_password")

        if password != confirm_password:
            flash("Passwords do not match!", "danger")
            return redirect(url_for("forgot_password"))

        cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cur.execute("SELECT email FROM users WHERE email=%s", (email,))
        user = cur.fetchone()

        if not user:
            flash("Email not found!", "danger")
            cur.close()
            return redirect(url_for("forgot_password"))

        cur.execute("UPDATE users SET password=%s WHERE email=%s", (password, email))
        mysql.connection.commit()
        cur.close()

        flash("Password updated successfully! You can now log in.", "success")
        return redirect(url_for("signin"))

    return render_template("forgot_password.html")


# ==============================
# LOGOUT
# ==============================
@app.route("/logout")
@login_required
def logout():
    session.clear()
    flash("Logged out successfully")
    return redirect(url_for("signin"))


#=====================================================================================================================================================

# ==============================
# ADMIN DASHBOARD
# ==============================
@app.route("/admin/dashboard")
@login_required
@role_required("admin")
def admin_dashboard():
    user = {
        "username": session.get("first_name", "User"),
        "name": f"{session.get('first_name','')} {session.get('last_name','')}".strip(),
        "email": session.get("email", "No Email")
    }
    return render_template("admin_dashboard.html", user=user)



# ==============================
# BOOK UPLOAD (ADMIN ONLY)
# ==============================
@app.route("/bookupload", methods=["GET", "POST"])
@login_required
@role_required("admin")
def bookupload():

    if request.method == "POST":

        success = save_book(
            request.form,
            request.files,   
            mysql,
            app.config["UPLOAD_FOLDER"]
        )

        if success:
            return redirect(url_for("bookupload"))

        return redirect(url_for("bookupload"))

    return render_template("bookupload.html")
#==============================================
# Book edit
#==============================================

@app.route("/bookedit", methods=["GET"])
@login_required
@role_required("admin")
def bookedit():
    search_query = request.args.get("search", "")
    page = request.args.get("page", 1, type=int)
    per_page = 10
    offset = (page - 1) * per_page

    cur = mysql.connection.cursor()

    if search_query:
        cur.execute("""
            SELECT COUNT(*) AS total FROM books
            WHERE book_name LIKE %s
        """, ("%" + search_query + "%",))
        total_books = cur.fetchone()["total"]

        cur.execute("""
            SELECT * FROM books
            WHERE book_name LIKE %s
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
        """, ("%" + search_query + "%", per_page, offset))
    else:
        cur.execute("SELECT COUNT(*) AS total FROM books")
        total_books = cur.fetchone()["total"]

        cur.execute("""
            SELECT * FROM books
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
        """, (per_page, offset))

    books = cur.fetchall()
    cur.close()

    total_pages = (total_books + per_page - 1) // per_page

    return render_template(
        "bookedit.html",
        books=books,
        search_query=search_query,
        page=page,
        total_pages=total_pages
    )
@app.route("/edit_book/<int:book_id>", methods=["GET", "POST"])
@login_required
@role_required("admin")
def edit_book(book_id):
    cur = mysql.connection.cursor()

    if request.method == "POST":
        book_name = request.form["book_name"]
        author_name = request.form["author_name"]
        publish_year = request.form["publish_year"]
        language = request.form["language"]
        category = request.form["category"]

        cur.execute("""
            UPDATE books
            SET book_name=%s,
                author_name=%s,
                publish_year=%s,
                language=%s,
                category=%s
            WHERE book_id=%s
        """, (book_name, author_name, publish_year,
              language, category, book_id))

        mysql.connection.commit()
        cur.close()

        flash("Book updated successfully!")
        return redirect(url_for("bookedit"))

    cur.execute("SELECT * FROM books WHERE book_id=%s", (book_id,))
    book = cur.fetchone()
    cur.close()

    return render_template("edit_book.html", book=book)

@app.route("/delete_book/<int:book_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_book(book_id):
    cur = mysql.connection.cursor()

    cur.execute("SELECT pdf_path FROM books WHERE book_id=%s", (book_id,))
    book = cur.fetchone()

    if book:
        pdf_path = os.path.join(app.static_folder, book["pdf_path"])
        if os.path.exists(pdf_path):
            os.remove(pdf_path)

    cur.execute("DELETE FROM books WHERE book_id=%s", (book_id,))
    mysql.connection.commit()
    cur.close()

    flash("Book deleted successfully!")
    return redirect(url_for("bookedit"))

# ==============================
# BOOK STATUS
# ==============================
@app.route("/bookstatus")
@login_required
@role_required("admin")
def bookstatus():
    return render_template("bookstatus.html")
#===================================================================================================================================================================================

# ==============================
# USER DASHBOARD
# ==============================
@app.route("/user/dashboard")
@login_required
@role_required("user")
def user_dashboard():

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    #Trending Books (Top 3)
    cur.execute("""
        SELECT b.*, COUNT(w.book_id) AS total_added
        FROM books b
        LEFT JOIN watchlist w ON b.book_id = w.book_id
        GROUP BY b.book_id
        ORDER BY total_added DESC
        LIMIT 3
    """)
    trending_books = cur.fetchall()

    #Get ALL watchlist IDs (IMPORTANT - no limit here)
    cur.execute("""
        SELECT book_id
        FROM watchlist
        WHERE user_email = %s
    """, (session['email'],))

    user_watchlist = cur.fetchall()
    watchlist_ids = [item['book_id'] for item in user_watchlist]

    #Latest 3 Watchlist Books
    cur.execute("""
        SELECT b.*
        FROM books b
        JOIN watchlist w ON b.book_id = w.book_id
        WHERE w.user_email = %s
        ORDER BY w.added_at DESC
        LIMIT 3
    """, (session['email'],))
    watchlist_books = cur.fetchall()

    #Latest 3 Bookmarks
    cur.execute("""
        SELECT bm.*, b.*
        FROM bookmarks bm
        JOIN books b ON bm.book_id = b.book_id
        WHERE bm.user_email = %s
        ORDER BY bm.created_at DESC
        LIMIT 3
    """, (session['email'],))
    bookmarked_books = cur.fetchall()

    #Recent 3 Books (Admin Added)
    cur.execute("""
        SELECT *
        FROM books
        ORDER BY created_at DESC
        LIMIT 3
    """)
    recent_books = cur.fetchall()

    cur.close()

    return render_template(
        "user_dashboard.html",
        trending_books=trending_books,
        watchlist_books=watchlist_books,
        watchlist_ids=watchlist_ids,
        bookmarked_books=bookmarked_books,
        recent_books=recent_books
    )
# ==============================
# SHOW BOOKS PAGE
# ==============================
@app.route("/books")
@login_required
@role_required("user")
def books():

    cur = mysql.connection.cursor()

    cur.execute("SELECT * FROM books")
    books_data = cur.fetchall()

    # Get user watchlist IDs
    cur.execute("""
        SELECT book_id FROM watchlist
        WHERE user_email = %s
    """, (session['email'],))
    user_watchlist = cur.fetchall()

    watchlist_ids = [item['book_id'] for item in user_watchlist]

    cur.close()

    return render_template(
        "bookshow.html",
        books=books_data,
        watchlist_ids=watchlist_ids
    ) 
    
    
# =========================
# watchlist
# =========================
@app.route("/toggle_watchlist/<int:book_id>")
@login_required
def toggle_watchlist(book_id):
    user_email = session.get("email")

    cur = mysql.connection.cursor()

    # Check if already exists
    cur.execute(
        "SELECT * FROM watchlist WHERE user_email=%s AND book_id=%s",
        (user_email, book_id)
    )
    existing = cur.fetchone()

    if existing:
        # Remove
        cur.execute(
            "DELETE FROM watchlist WHERE user_email=%s AND book_id=%s",
            (user_email, book_id)
        )
        mysql.connection.commit()
        flash("Removed from watchlist!")
    else:
        # Add
        cur.execute(
            "INSERT INTO watchlist (user_email, book_id) VALUES (%s, %s)",
            (user_email, book_id)
        )
        mysql.connection.commit()
        flash("Added to watchlist!")

    cur.close()
    return redirect(url_for("books"))
@app.route("/user/read/<int:book_id>")
@login_required
def read_book(book_id):
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # Fetch book from DB
    cur.execute("SELECT * FROM books WHERE book_id=%s", (book_id,))
    book = cur.fetchone()
    if not book:
        cur.close()
        return "Book not found", 404

    # Fetch user's last bookmark for this book
    cur.execute("""
        SELECT page_number FROM bookmarks
        WHERE user_email=%s AND book_id=%s
    """, (session['email'], book_id))
    bookmark = cur.fetchone()
    cur.close()

    start_page = bookmark['page_number'] if bookmark else 1

    # Render template with filename, book info, and last bookmarked page
    return render_template(
        "bookread.html",
        filename=book['pdf_path'],
        book=book,
        start_page=start_page
    )

from flask import request, session, jsonify

@app.route("/bookmark", methods=["POST"])
@login_required
def save_bookmark():
    user_email = session['email']
    book_id = request.form.get("book_id")
    page_number = request.form.get("page_number")

    if not book_id or not page_number:
        return jsonify({"status": "error", "message": "Missing data"}), 400

    cur = mysql.connection.cursor()

    # Insert new or update existing bookmark
    cur.execute("""
        INSERT INTO bookmarks (user_email, book_id, page_number)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE page_number=%s
    """, (user_email, book_id, page_number, page_number))

    mysql.connection.commit()
    cur.close()

    return jsonify({"status": "success", "message": "Bookmark saved!"})

@app.route("/history")
@login_required
@role_required("user")
def history():

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    #Get ALL watchlist IDs (no limit for icon highlight)
    cur.execute("""
        SELECT book_id
        FROM watchlist
        WHERE user_email = %s
    """, (session['email'],))

    user_watchlist = cur.fetchall()
    watchlist_ids = [item['book_id'] for item in user_watchlist]

    #Latest 3 Watchlist Books
    cur.execute("""
        SELECT b.*, w.added_at
        FROM books b
        JOIN watchlist w ON b.book_id = w.book_id
        WHERE w.user_email = %s
        ORDER BY w.added_at DESC
        LIMIT 3
    """, (session['email'],))
    watchlist_books = cur.fetchall()

    #Latest 3 Bookmarks
    cur.execute("""
        SELECT b.*, bm.page_number, bm.id AS bookmark_id, bm.created_at
        FROM bookmarks bm
        JOIN books b ON bm.book_id = b.book_id
        WHERE bm.user_email = %s
        ORDER BY bm.created_at DESC
        LIMIT 3
    """, (session['email'],))
    bookmarked_books = cur.fetchall()

    cur.close()

    return render_template(
        "history.html",
        watchlist_books=watchlist_books,
        watchlist_ids=watchlist_ids,
        bookmarked_books=bookmarked_books
    )
    
@app.route("/panding")
@login_required
@role_required("user")
def panding():
    cur = mysql.connection.cursor()

    #Get current user's watchlist IDs (if needed in template)
    cur.execute("""
        SELECT book_id FROM watchlist
        WHERE user_email = %s
    """, (session['email'],))
    user_watchlist = cur.fetchall()
    watchlist_ids = [item['book_id'] for item in user_watchlist]

    #User Bookmarks (history) – latest bookmarks first
    cur.execute("""
        SELECT b.*, bm.page_number, bm.id AS bookmark_id
        FROM bookmarks bm
        JOIN books b ON bm.book_id = b.book_id
        WHERE bm.user_email = %s
        ORDER BY bm.id DESC
    """, (session['email'],))
    bookmarked_books = cur.fetchall()

    cur.close()

    return render_template(
        "panding.html",
        bookmarked_books=bookmarked_books,
        watchlist_ids=watchlist_ids
    )


@app.route("/fav")
@login_required
@role_required("user")
def fav():
    cur = mysql.connection.cursor()

    # Get all books in current user's watchlist
    cur.execute("""
        SELECT b.*
        FROM books b
        JOIN watchlist w ON b.book_id = w.book_id
        WHERE w.user_email = %s
        ORDER BY w.added_at DESC
    """, (session['email'],))
    watchlist_books = cur.fetchall()

    cur.close()

    return render_template(
        "fav.html",
        watchlist_books=watchlist_books
    )
    

# Detect emotion using Ollama
def detect_emotion(text):
    prompt = f"""
    Respond with ONLY ONE word from:
    happy, sad, angry, romantic, suspense, fear,
    motivational, calm, neutral.

    Text: {text[:500]}
    """

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": "llama3",
                "prompt": prompt,
                "stream": False
            },
            proxies={"http": None, "https": None},
            timeout=30
        )

        emotion = response.json().get("response", "neutral").strip().lower()
        return emotion

    except Exception as e:
        print("Ollama connection failed:", e)
        return "neutral"


#Modify text slightly for emotional effect
def apply_emotion_style(text, emotion):

    if emotion == "happy":
        return "Read this cheerfully and energetically: " + text

    elif emotion == "sad":
        return "Read this slowly with deep sadness: " + text

    elif emotion == "angry":
        return "Read this strongly with intensity: " + text

    elif emotion == "romantic":
        return "Read this softly and warmly: " + text

    elif emotion == "suspense":
        return "Read this slowly with suspense and tension: " + text

    elif emotion == "fear":
        return "Read this with a slightly trembling tone: " + text

    elif emotion == "motivational":
        return "Read this in a powerful motivational tone: " + text

    elif emotion == "calm":
        return "Read this calmly and peacefully: " + text

    else:
        return text


#Route for HTML page
@app.route("/read_page", methods=["POST"])
def read_page():

    data = request.get_json()
    page_text = data.get("text", "")

    if not page_text.strip():
        return "No text found", 400

    print("Detecting emotion using Ollama...\n")

    # 1️⃣ Detect emotion
    emotion = detect_emotion(page_text)

    print("Emotion detected:", emotion)

    # 2️⃣ Apply emotion style
    styled_text = apply_emotion_style(page_text, emotion)

    # 3️⃣ Convert to speech (no saving file)
    tts = gTTS(styled_text, lang="en")

    audio_buffer = BytesIO()
    tts.write_to_fp(audio_buffer)
    audio_buffer.seek(0)

    return send_file(
        audio_buffer,
        mimetype="audio/mpeg"
    )    


# ==============================
# RUN APP
# ==============================
if __name__ == "__main__":
    app.run(debug=True)