import os, random, sqlite3, json, uuid
from datetime import datetime, date, timedelta
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "database" / "agrismart.db"
UPLOAD_DIR = BASE / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
(DB_PATH.parent).mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)
ALLOWED = {"png", "jpg", "jpeg", "webp"}

MODEL_PATH = Path(os.getenv("MODEL_PATH", str(BASE / "ai_models" / "agrismart_mobilenetv2.keras")))
CLASS_NAMES_PATH = Path(os.getenv("CLASS_NAMES_PATH", str(BASE / "ai_models" / "class_names.json")))
_disease_model = None
_disease_labels = None
_disease_model_error = None

def load_disease_model():
    """Load the trained Keras model once, when a user first submits an image."""
    global _disease_model, _disease_labels, _disease_model_error
    if _disease_model is not None:
        return _disease_model, _disease_labels, None
    if _disease_model_error:
        return None, None, _disease_model_error
    try:
        if not MODEL_PATH.is_file() or not CLASS_NAMES_PATH.is_file():
            raise FileNotFoundError(
                f"Expected model at {MODEL_PATH} and labels at {CLASS_NAMES_PATH}"
            )
        import tensorflow as tf
        _disease_model = tf.keras.models.load_model(str(MODEL_PATH), compile=False)
        with CLASS_NAMES_PATH.open("r", encoding="utf-8") as file:
            _disease_labels = json.load(file)
        if not isinstance(_disease_labels, list):
            raise ValueError("class_names.json must contain a JSON list.")
        output_count = int(_disease_model.output_shape[-1])
        if len(_disease_labels) != output_count:
            raise ValueError(f"Model has {output_count} outputs but {len(_disease_labels)} labels.")
        return _disease_model, _disease_labels, None
    except Exception as exc:
        _disease_model_error = str(exc)
        return None, None, _disease_model_error


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
          password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'farmer', language TEXT DEFAULT 'en',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS farms(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, farm_name TEXT,
          district TEXT, area REAL DEFAULT 1, soil_type TEXT DEFAULT 'Loamy',
          crop TEXT DEFAULT 'Tomato', sowing_date TEXT, FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS detections(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, filename TEXT, result TEXT,
          confidence REAL, mode TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS expenses(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, category TEXT, amount REAL,
          note TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS labour(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, worker_name TEXT,
          workers INTEGER, daily_wage REAL, days REAL, advance REAL DEFAULT 0,
          total REAL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS activities(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, due_date TEXT,
          status TEXT DEFAULT 'Pending');
        CREATE TABLE IF NOT EXISTS chat(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, question TEXT, answer TEXT,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        admin_email = os.getenv("ADMIN_EMAIL", "admin@agrismart.local")
        admin_password = os.getenv("ADMIN_PASSWORD", "ChangeMe123!")
        row = con.execute("SELECT id FROM users WHERE email=?", (admin_email,)).fetchone()
        if not row:
            con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                        ("Administrator", admin_email, generate_password_hash(admin_password), "admin"))
        expert_email = "expert@agrismart.local"
        if not con.execute("SELECT id FROM users WHERE email=?", (expert_email,)).fetchone():
            con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                        ("Agriculture Expert", expert_email, generate_password_hash("Expert123!"), "expert"))

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def role_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapper
    return deco

def get_farm(user_id):
    with db() as con:
        return con.execute("SELECT * FROM farms WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()

@app.context_processor
def inject_globals():
    return {"lang": session.get("language", "en"), "user_name": session.get("name", "")}

@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name, email, password = request.form.get("name","").strip(), request.form.get("email","").lower().strip(), request.form.get("password","")
        if not name or not email or len(password) < 8:
            flash("Enter your name, email and a password of at least 8 characters.", "error")
            return render_template("register.html")
        try:
            with db() as con:
                cur = con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                                  (name,email,generate_password_hash(password),"farmer"))
                con.execute("INSERT INTO farms(user_id,farm_name) VALUES(?,?)",(cur.lastrowid,"My Farm"))
            flash("Account created. Please sign in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("That email is already registered.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email, password = request.form.get("email","").lower().strip(), request.form.get("password","")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"], language=user["language"] or "en")
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/language", methods=["POST"])
@login_required
def language():
    choice = request.form.get("language","en")
    if choice not in ("en","kn"): choice = "en"
    session["language"] = choice
    with db() as con:
        con.execute("UPDATE users SET language=? WHERE id=?", (choice,session["user_id"]))
    return redirect(request.referrer or url_for("dashboard"))

@app.route("/dashboard")
@login_required
def dashboard():
    role = session["role"]
    if role == "admin":
        with db() as con:
            stats = {
                "farmers": con.execute("SELECT COUNT(*) FROM users WHERE role='farmer'").fetchone()[0],
                "experts": con.execute("SELECT COUNT(*) FROM users WHERE role='expert'").fetchone()[0],
                "farms": con.execute("SELECT COUNT(*) FROM farms").fetchone()[0],
                "detections": con.execute("SELECT COUNT(*) FROM detections").fetchone()[0]}
        return render_template("admin.html", stats=stats)
    if role == "expert":
        with db() as con:
            farmers = con.execute("""SELECT u.name,u.email,f.district,f.crop,f.soil_type
                FROM users u LEFT JOIN farms f ON f.user_id=u.id WHERE u.role='farmer' ORDER BY u.name""").fetchall()
            detections = con.execute("""SELECT d.*,u.name FROM detections d LEFT JOIN users u ON u.id=d.user_id
                ORDER BY d.id DESC LIMIT 10""").fetchall()
        return render_template("expert.html", farmers=farmers, detections=detections)
    farm = get_farm(session["user_id"])
    with db() as con:
        expenses = con.execute("SELECT * FROM expenses WHERE user_id=? ORDER BY id DESC LIMIT 5",(session["user_id"],)).fetchall()
        tasks = con.execute("SELECT * FROM activities WHERE user_id=? ORDER BY due_date LIMIT 8",(session["user_id"],)).fetchall()
    return render_template("farmer.html", farm=farm, expenses=expenses, tasks=tasks)

@app.route("/farm", methods=["GET","POST"])
@login_required
def farm():
    if session["role"] != "farmer":
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        vals = (request.form.get("farm_name","My Farm"), request.form.get("district",""),
                float(request.form.get("area") or 1), request.form.get("soil_type","Loamy"),
                request.form.get("crop","Tomato"), request.form.get("sowing_date") or None, session["user_id"])
        with db() as con:
            existing = con.execute("SELECT id FROM farms WHERE user_id=?",(session["user_id"],)).fetchone()
            if existing:
                con.execute("""UPDATE farms SET farm_name=?,district=?,area=?,soil_type=?,crop=?,sowing_date=? WHERE user_id=?""", vals)
            else:
                con.execute("""INSERT INTO farms(farm_name,district,area,soil_type,crop,sowing_date,user_id)
                    VALUES(?,?,?,?,?,?,?)""", vals)
        flash("Farm details saved.", "success")
        return redirect(url_for("farm"))
    return render_template("farm.html", farm=get_farm(session["user_id"]))

@app.route("/sensors")
@login_required
def sensors():
    farm = get_farm(session["user_id"]) if session.get("role") == "farmer" else None
    return render_template("sensors.html", default_crop=(farm["crop"] if farm else "Tomato"))

@app.route("/api/sensors")
@login_required
def sensor_api():
    # Demonstration data only; these are NOT readings from physical sensors.
    data = {"soil_temp":round(random.uniform(21,34),1),"soil_moisture":round(random.uniform(25,75),1),
      "soil_humidity":round(random.uniform(35,80),1),"air_temp":round(random.uniform(23,37),1),
      "air_humidity":round(random.uniform(40,90),1),"ph":round(random.uniform(5.5,8.0),1),
      "rainfall":round(random.uniform(0,18),1),"light":round(random.uniform(200,950),0),
      "tank":round(random.uniform(15,100),1),"nitrogen":round(random.uniform(20,90),0),
      "phosphorus":round(random.uniform(10,70),0),"potassium":round(random.uniform(15,100),0)}
    data["advice"] = "Check irrigation: simulated soil moisture is low." if data["soil_moisture"] < 35 else "Simulated readings look within the demo range."
    return jsonify(data)

@app.route("/disease", methods=["GET","POST"])
@login_required
def disease():
    result = None
    if request.method == "POST":
        f = request.files.get("leaf_image")
        if not f or not f.filename:
            flash("Choose a leaf image first.", "error")
        elif "." not in f.filename or f.filename.rsplit(".",1)[1].lower() not in ALLOWED:
            flash("Upload a JPG, JPEG, PNG or WEBP image.", "error")
        else:
            filename = secure_filename(f"{uuid.uuid4().hex}_{f.filename}")
            image_path = UPLOAD_DIR / filename
            f.save(image_path)
            model, labels, model_error = load_disease_model()

            if model is None:
                result = {
                    "filename": filename, "mode": "MODEL UNAVAILABLE",
                    "label": "Prediction unavailable", "confidence": None,
                    "message": "The image was uploaded, but the trained model could not be loaded.",
                    "next": model_error
                }
            else:
                try:
                    import numpy as np
                    import tensorflow as tf
                    from tensorflow.keras.applications.mobilenet_v2 import preprocess_input

                    image = tf.keras.utils.load_img(
                        str(image_path), target_size=(224, 224), color_mode="rgb"
                    )
                    image_array = tf.keras.utils.img_to_array(image)
                    image_array = np.expand_dims(image_array, axis=0)
                    image_array = preprocess_input(image_array)
                    scores = model.predict(image_array, verbose=0)[0]
                    index = int(np.argmax(scores))
                    confidence = float(scores[index]) * 100.0
                    label = str(labels[index]).replace("__", " — ").replace("_", " ")
                    result = {
                        "filename": filename, "mode": "AI MODEL PREDICTION",
                        "label": label, "confidence": round(confidence, 2),
                        "message": "AI screening result only; this is not a confirmed diagnosis.",
                        "next": "Check symptoms and confirm with a local agriculture expert before treatment."
                    }
                except Exception as exc:
                    result = {
                        "filename": filename, "mode": "PREDICTION ERROR",
                        "label": "Prediction unavailable", "confidence": None,
                        "message": "The image was uploaded, but prediction failed.",
                        "next": str(exc)
                    }

            with db() as con:
                con.execute(
                    "INSERT INTO detections(user_id,filename,result,confidence,mode) VALUES(?,?,?,?,?)",
                    (session["user_id"], filename, result["label"],
                     result["confidence"], result["mode"])
                )
    return render_template("disease.html", result=result)

@app.route("/crop-plan", methods=["GET","POST"])
@login_required
def crop_plan():
    farm = get_farm(session["user_id"])
    crop = request.form.get("crop") or (farm["crop"] if farm else "Tomato")
    sowing = request.form.get("sowing_date") or (farm["sowing_date"] if farm else "")
    stages = [
      ("Land preparation","Prepare and level the field; use a soil test to guide amendments."),
      ("Seed selection","Choose certified seed suited to the local season and variety."),
      ("Sowing / transplanting","Follow spacing and depth recommendations for the selected variety."),
      ("Early growth","Monitor germination, weeds, moisture and missing plants."),
      ("Nutrition","Apply nutrients based on soil test and local agricultural guidance."),
      ("Pest and disease monitoring","Inspect plants regularly; use integrated pest management."),
      ("Flowering / fruiting","Avoid water stress and monitor crop-specific nutrient needs."),
      ("Harvest preparation","Check crop maturity indicators and arrange labour/storage."),
      ("Harvest and storage","Harvest at the correct maturity and dry/store safely.")]
    return render_template("crop_plan.html", crop=crop, sowing=sowing, stages=stages)

@app.route("/finance", methods=["GET","POST"])
@login_required
def finance():
    result = None
    if request.method == "POST":
        fields = ["seeds","fertilizer","pesticide","irrigation","electricity","labour","machinery","transport","packaging","other"]
        costs = {k:max(0,float(request.form.get(k) or 0)) for k in fields}
        production=max(0,float(request.form.get("production") or 0))
        price=max(0,float(request.form.get("price") or 0))
        total=sum(costs.values()); revenue=production*price
        result={"costs":costs,"total":total,"revenue":revenue,"profit":revenue-total,
                "margin":(revenue-total)/revenue*100 if revenue else 0}
        with db() as con:
            for category, amount in costs.items():
                if amount:
                    con.execute("INSERT INTO expenses(user_id,category,amount) VALUES(?,?,?)",(session["user_id"],category,amount))
    return render_template("finance.html", result=result)

@app.route("/labour", methods=["GET","POST"])
@login_required
def labour():
    if request.method == "POST":
        name=request.form.get("worker_name","").strip()
        workers=max(0,int(request.form.get("workers") or 0))
        wage=max(0,float(request.form.get("daily_wage") or 0))
        days=max(0,float(request.form.get("days") or 0))
        advance=max(0,float(request.form.get("advance") or 0))
        total=workers*wage*days
        with db() as con:
            con.execute("INSERT INTO labour(user_id,worker_name,workers,daily_wage,days,advance,total) VALUES(?,?,?,?,?,?,?)",
                        (session["user_id"],name,workers,wage,days,advance,total))
        flash(f"Labour record saved. Balance due: ₹{max(0,total-advance):,.2f}", "success")
    with db() as con:
        records=con.execute("SELECT * FROM labour WHERE user_id=? ORDER BY id DESC",(session["user_id"],)).fetchall()
    return render_template("labour.html", records=records)

@app.route("/assistant", methods=["GET","POST"])
@login_required
def assistant():
    answer=None
    if request.method=="POST":
        q=request.form.get("question","").strip()
        low=q.lower()
        if any(w in low for w in ["water","irrigat","ನೀರು","ನೀರಾವರಿ"]):
            answer="Check soil moisture before irrigating. Water requirements depend on crop, soil, weather and growth stage; avoid fixed schedules without local guidance."
        elif any(w in low for w in ["harvest","ಕೊಯ್ಲು"]):
            answer="Harvest timing depends on crop variety and maturity signs. Check local package-of-practices guidance and inspect the crop before harvesting."
        elif any(w in low for w in ["yellow","leaf","disease","ಹಳದಿ","ರೋಗ"]):
            answer="Yellowing can have several causes, including nutrient deficiency, water stress, pests or disease. Upload a clear leaf photo for review; this demo currently has no trained diagnosis model."
        elif any(w in low for w in ["soil","ಮಣ್ಣು"]):
            answer="A laboratory soil test is the best way to assess pH and nutrients. Match crop choice to soil type, drainage, water availability and season."
        else:
            answer="Tell me your crop, district, soil type, sowing date and the symptom or problem. I can provide general guidance; confirm critical decisions with your local agriculture department or KVK."
        with db() as con:
            con.execute("INSERT INTO chat(user_id,question,answer) VALUES(?,?,?)",(session["user_id"],q,answer))
    return render_template("assistant.html", answer=answer)

@app.route("/reports.csv")
@login_required
def reports_csv():
    import csv, io
    output=io.StringIO()
    writer=csv.writer(output); writer.writerow(["Category","Amount (INR)","Date"])
    with db() as con:
        rows=con.execute("SELECT category,amount,created_at FROM expenses WHERE user_id=?",(session["user_id"],)).fetchall()
    for r in rows: writer.writerow([r["category"],r["amount"],r["created_at"]])
    from flask import Response
    return Response(output.getvalue(),mimetype="text/csv",headers={"Content-Disposition":"attachment; filename=agrismart_expenses.csv"})

@app.errorhandler(413)
def too_large(e):
    flash("Image is too large. Maximum upload size is 5 MB.", "error")
    return redirect(url_for("disease"))

@app.route("/health")
def health():
    return jsonify(status="ok", app="AgriSmart AI")

with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT",5000)), debug=os.getenv("FLASK_DEBUG")=="1")
