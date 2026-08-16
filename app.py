from flask import Flask, render_template, request, jsonify
from database import init_db, get_connection
from datetime import date, datetime

app = Flask(__name__)

init_db()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/books", methods=["POST"])
def add_book():
    data = request.get_json()

    isbn = data.get("isbn")
    title = data.get("title")
    author = data.get("author")
    genre = data.get("genre")
    quantity = data.get("quantity")

    if not isbn or not title or not author or not genre or not quantity:
        return jsonify({"message": "Please fill in all required fields."}), 400

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO books (isbn, title, author, genre, quantity)
            VALUES (?, ?, ?, ?, ?)
        """, (isbn, title, author, genre, quantity))

        connection.commit()

    except Exception:
        connection.close()
        return jsonify({"message": "A book with this ISBN already exists."}), 400

    connection.close()

    return jsonify({"message": "Book added successfully!"})


@app.route("/books", methods=["GET"])
def get_books():
    search = request.args.get("search", "").strip()

    connection = get_connection()

    if search:
        books = connection.execute("""
            SELECT * FROM books
            WHERE isbn LIKE ?
               OR title LIKE ?
               OR author LIKE ?
               OR genre LIKE ?
            ORDER BY id DESC
        """, (
            f"%{search}%",
            f"%{search}%",
            f"%{search}%",
            f"%{search}%"
        )).fetchall()
    else:
        books = connection.execute("""
            SELECT * FROM books
            ORDER BY id DESC
        """).fetchall()

    connection.close()

    return jsonify([dict(book) for book in books])


@app.route("/books/<int:book_id>", methods=["PUT"])
def update_book(book_id):
    data = request.get_json()

    title = data.get("title")
    author = data.get("author")
    genre = data.get("genre")
    quantity = data.get("quantity")

    if not title or not author or not genre or not quantity:
        return jsonify({"message": "Please fill in all fields."}), 400

    connection = get_connection()

    cursor = connection.execute("""
        UPDATE books
        SET title = ?, author = ?, genre = ?, quantity = ?
        WHERE id = ?
    """, (title, author, genre, quantity, book_id))

    connection.commit()

    if cursor.rowcount == 0:
        connection.close()
        return jsonify({"message": "Book not found."}), 404

    connection.close()

    return jsonify({"message": "Book updated successfully!"})


@app.route("/books/<int:book_id>", methods=["DELETE"])
def delete_book(book_id):
    connection = get_connection()

    cursor = connection.execute("""
        DELETE FROM books
        WHERE id = ?
    """, (book_id,))

    connection.commit()

    if cursor.rowcount == 0:
        connection.close()
        return jsonify({"message": "Book not found."}), 404

    connection.close()

    return jsonify({"message": "Book deleted successfully!"})


@app.route("/members", methods=["POST"])
def add_member():
    data = request.get_json()

    name = data.get("name")
    contact = data.get("contact")

    if not name or not contact:
        return jsonify({"message": "Please fill in all member fields."}), 400

    connection = get_connection()

    connection.execute("""
        INSERT INTO members (name, contact)
        VALUES (?, ?)
    """, (name, contact))

    connection.commit()
    connection.close()

    return jsonify({"message": "Member registered successfully!"})


@app.route("/members", methods=["GET"])
def get_members():
    connection = get_connection()

    members = connection.execute("""
        SELECT * FROM members
        ORDER BY id DESC
    """).fetchall()

    connection.close()

    return jsonify([dict(member) for member in members])


@app.route("/borrow", methods=["POST"])
def borrow_book():
    data = request.get_json()

    book_id = data.get("book_id")
    member_id = data.get("member_id")
    due_date = data.get("due_date")

    if not book_id or not member_id or not due_date:
        return jsonify({"message": "Please fill in all borrowing fields."}), 400

    connection = get_connection()

    book = connection.execute(
        "SELECT * FROM books WHERE id = ?",
        (book_id,)
    ).fetchone()

    if not book:
        connection.close()
        return jsonify({"message": "Book not found."}), 404

    member = connection.execute(
        "SELECT * FROM members WHERE id = ?",
        (member_id,)
    ).fetchone()

    if not member:
        connection.close()
        return jsonify({"message": "Member not found."}), 404

    if book["quantity"] <= 0:
        connection.close()
        return jsonify({"message": "No available copies of this book."}), 400

    connection.execute("""
        UPDATE books
        SET quantity = quantity - 1
        WHERE id = ?
    """, (book_id,))

    connection.execute("""
        INSERT INTO transactions
        (book_id, member_id, borrow_date, due_date)
        VALUES (?, ?, ?, ?)
    """, (
        book_id,
        member_id,
        date.today().isoformat(),
        due_date
    ))

    connection.commit()
    connection.close()

    return jsonify({"message": "Book borrowed successfully!"})


@app.route("/return/<int:transaction_id>", methods=["PUT"])
def return_book(transaction_id):
    connection = get_connection()

    transaction = connection.execute("""
        SELECT * FROM transactions
        WHERE id = ?
    """, (transaction_id,)).fetchone()

    if not transaction:
        connection.close()
        return jsonify({"message": "Transaction not found."}), 404

    if transaction["return_date"]:
        connection.close()
        return jsonify({"message": "Book already returned."}), 400

    return_date = date.today().isoformat()

    due_date = datetime.strptime(
        transaction["due_date"], "%Y-%m-%d"
    ).date()

    late_days = max((date.today() - due_date).days, 0)
    late_fee = late_days * 1

    connection.execute("""
        UPDATE transactions
        SET return_date = ?, late_fee = ?
        WHERE id = ?
    """, (
        return_date,
        late_fee,
        transaction_id
    ))

    connection.execute("""
        UPDATE books
        SET quantity = quantity + 1
        WHERE id = ?
    """, (transaction["book_id"],))

    connection.commit()
    connection.close()

    return jsonify({
        "message": f"Book returned successfully! Late fee: ${late_fee}"
    })


@app.route("/transactions", methods=["GET"])
def get_transactions():
    connection = get_connection()

    transactions = connection.execute("""
        SELECT
            transactions.id,
            books.title AS book_title,
            members.name AS member_name,
            transactions.borrow_date,
            transactions.due_date,
            transactions.return_date,
            transactions.late_fee
        FROM transactions
        JOIN books ON transactions.book_id = books.id
        JOIN members ON transactions.member_id = members.id
        ORDER BY transactions.id DESC
    """).fetchall()

    connection.close()

    return jsonify([dict(transaction) for transaction in transactions])


if __name__ == "__main__":
    app.run(debug=True)