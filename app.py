"""ResultPro AI — local academic results manager."""
import os, sqlite3, hashlib, hmac, secrets, time, io, re
from pathlib import Path
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Request, Depends, Response
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("RESULTPRO_DB", ROOT / "data" / "resultpro.db"))
app = FastAPI(title="ResultPro AI", version="1.0.0")
SESSION_SECONDS = 8 * 3600

@app.middleware("http")
async def security_headers(request:Request, call_next):
    # Local-only default; reject cross-origin write attempts when Origin is supplied.
    origin=request.headers.get("origin")
    if request.method not in ("GET","HEAD","OPTIONS") and origin and origin!=str(request.base_url).rstrip("/"):
        return JSONResponse({"detail":"Cross-origin write rejected."},status_code=403)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="same-origin"
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    if request.url.path.startswith("/api/"):response.headers["Cache-Control"]="no-store"
    return response


@contextmanager
def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 240000).hex()
    return salt + ":" + digest

def verify_password(password, encoded):
    return hmac.compare_digest(hash_password(password, encoded.split(":")[0]), encoded)

def query(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params)]

def fetch(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS classes(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS students(id INTEGER PRIMARY KEY, roll TEXT UNIQUE NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL DEFAULT '', class_id INTEGER NOT NULL REFERENCES classes(id));
        CREATE TABLE IF NOT EXISTS subjects(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, credits INTEGER NOT NULL CHECK(credits BETWEEN 1 AND 6), class_id INTEGER NOT NULL REFERENCES classes(id));
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','teacher','student')), student_id INTEGER REFERENCES students(id), subject_id INTEGER REFERENCES subjects(id));
        CREATE TABLE IF NOT EXISTS exams(id INTEGER PRIMARY KEY, name TEXT NOT NULL, term TEXT NOT NULL, date TEXT NOT NULL, class_id INTEGER NOT NULL REFERENCES classes(id), published INTEGER NOT NULL DEFAULT 0, UNIQUE(name,term,class_id));
        CREATE TABLE IF NOT EXISTS marks(student_id INTEGER NOT NULL REFERENCES students(id), subject_id INTEGER NOT NULL REFERENCES subjects(id), exam_id INTEGER NOT NULL REFERENCES exams(id), score REAL NOT NULL CHECK(score BETWEEN 0 AND 100), PRIMARY KEY(student_id,subject_id,exam_id));
        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL);
        """)
        if c.execute("SELECT 1 FROM users LIMIT 1").fetchone(): return
        c.executemany("INSERT INTO classes(name) VALUES (?)", [("BS Computer Science – A",), ("BS Computer Science – B",)])
        roster=[("CS-24001","Ayesha Khan","ayesha@example.test",1),("CS-24002","Muhammad Ahmed","ahmed@example.test",1),("CS-24003","Fatima Ali","fatima@example.test",1),("CS-24004","Hamza Iqbal","hamza@example.test",1),("CS-24005","Zainab Shah","zainab@example.test",1),("CS-24006","Bilal Raza","bilal@example.test",1),("CS-24007","Hira Aslam","hira@example.test",1),("CS-24008","Usman Tariq","usman@example.test",1),("CS-24009","Sara Noor","sara@example.test",2),("CS-24010","Omar Hassan","omar@example.test",2)]
        c.executemany("INSERT INTO students(roll,name,email,class_id) VALUES (?,?,?,?)", roster)
        c.executemany("INSERT INTO subjects(code,name,credits,class_id) VALUES (?,?,?,?)",[("CS201","Data Structures",3,1),("CS202","Database Systems",3,1),("CS203","Artificial Intelligence",3,1),("MT201","Discrete Mathematics",3,1),("CS211","Programming Fundamentals",3,2),("MT211","Calculus",3,2)])
        c.executemany("INSERT INTO exams(name,term,date,class_id,published) VALUES (?,?,?,?,?)",[("Quiz 1","Fall 2026","2026-09-09",1,1),("Midterm","Fall 2026","2026-10-21",1,1),("Final Examination","Fall 2026","2026-12-15",1,1),("Final Examination","Fall 2026","2026-12-15",2,0)])
        c.execute("INSERT INTO users(username,password,name,role) VALUES (?,?,?,?)",("admin",hash_password("Admin@123"),"Academic Admin","admin"))
        c.execute("INSERT INTO users(username,password,name,role,subject_id) VALUES (?,?,?,?,?)",("teacher",hash_password("Teacher@123"),"Ms. Sara Malik","teacher",1))
        for i,row in enumerate(roster,1):
            c.execute("INSERT INTO users(username,password,name,role,student_id) VALUES (?,?,?,?,?)",("student" if i==1 else row[0].lower(),hash_password("Student@123"),row[1],"student",i))
        bases=[91,79,88,62,95,48,83,69]
        for e in range(1,4):
            for i,b in enumerate(bases,1):
                for s in range(1,5):
                    score=max(0,min(100,b + (s*7+i*3+e*2)%13-6 +(e-2)*3))
                    c.execute("INSERT INTO marks VALUES (?,?,?,?)",(i,s,e,score))
        for i in (9,10):
            for s in (5,6):
                c.execute("INSERT INTO marks VALUES (?,?,?,?)",(i,s,4,78+i%3+s%4))

init_db()

def current_user(request: Request):
    token=request.cookies.get("rp_session","")
    if not token: raise HTTPException(401,"Please sign in.")
    with db() as c:
        u=fetch(c,"SELECT u.id,u.username,u.name,u.role,u.student_id,u.subject_id FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires>?",(hashlib.sha256(token.encode()).hexdigest(),int(time.time())))
    if not u: raise HTTPException(401,"Session expired. Please sign in.")
    return u

def admin(u=Depends(current_user)):
    if u["role"]!="admin": raise HTTPException(403,"Administrator access required.")
    return u

def staff(u=Depends(current_user)):
    if u["role"]=="student": raise HTTPException(403,"Staff access required.")
    return u

def allowed_class(c,u,class_id):
    if u["role"]=="admin": return True
    if u["role"]=="teacher": return bool(fetch(c,"SELECT id FROM subjects WHERE id=? AND class_id=?",(u["subject_id"],class_id)))
    return bool(fetch(c,"SELECT id FROM students WHERE id=? AND class_id=?",(u["student_id"],class_id)))

def required_row(c,table,id):
    r=fetch(c,f"SELECT * FROM {table} WHERE id=?",(id,))
    if not r: raise HTTPException(404,"Record not found.")
    return r

def safe_write(c,sql,params):
    try: return c.execute(sql,params).lastrowid
    except sqlite3.IntegrityError: raise HTTPException(400,"Duplicate record or invalid reference.")

class Login(BaseModel):
    username:str=Field(min_length=1,max_length=80)
    password:str=Field(min_length=1,max_length=200)
class PasswordChange(BaseModel):
    current_password:str=Field(min_length=1,max_length=200)
    new_password:str=Field(min_length=8,max_length=200)
class CleanInput(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def trim_record_text(cls, value, info):
        return value.strip() if isinstance(value,str) and info.field_name!="password" else value
class ClassInput(CleanInput):
    name:str=Field(min_length=2,max_length=100)
class StudentInput(CleanInput):
    roll:str=Field(min_length=2,max_length=32)
    name:str=Field(min_length=2,max_length=100)
    email:str=Field(default="",max_length=140)
    class_id:int
    password:str=Field(default="",max_length=200)
class SubjectInput(CleanInput):
    code:str=Field(min_length=2,max_length=24)
    name:str=Field(min_length=2,max_length=100)
    credits:int=Field(ge=1,le=6)
    class_id:int
class TeacherInput(CleanInput):
    username:str=Field(min_length=3,max_length=80)
    name:str=Field(min_length=2,max_length=100)
    subject_id:int
    password:str=Field(default="",max_length=200)
class ExamInput(CleanInput):
    name:str=Field(min_length=2,max_length=100)
    term:str=Field(min_length=2,max_length=50)
    date:str=Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    class_id:int
class MarkItem(BaseModel):
    student_id:int
    subject_id:int
    score:float=Field(ge=0,le=100)
class MarkBatch(BaseModel):
    exam_id:int
    marks:list[MarkItem]=Field(min_length=1,max_length=3000)

@app.post("/api/login")
def login(body:Login,response:Response):
    with db() as c:
        u=fetch(c,"SELECT * FROM users WHERE username=?",(body.username.lower().strip(),))
        if not u or not verify_password(body.password,u["password"]): raise HTTPException(401,"Invalid username or password.")
        token=secrets.token_urlsafe(32)
        c.execute("DELETE FROM sessions WHERE expires<=?",(int(time.time()),))
        c.execute("INSERT INTO sessions VALUES (?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),u["id"],int(time.time())+SESSION_SECONDS))
    response.set_cookie("rp_session",token,httponly=True,samesite="strict",max_age=SESSION_SECONDS,secure=os.getenv("RESULTPRO_SECURE_COOKIE")=="1")
    return {k:v for k,v in u.items() if k!="password"}

@app.post("/api/logout")
def logout(request:Request,response:Response):
    token=request.cookies.get("rp_session","")
    with db() as c: c.execute("DELETE FROM sessions WHERE token_hash=?",(hashlib.sha256(token.encode()).hexdigest(),))
    response.delete_cookie("rp_session")
    return {"ok":True}
@app.get("/api/me")
def me(u=Depends(current_user)): return u
@app.post("/api/password")
def change_password(body:PasswordChange,request:Request,u=Depends(current_user)):
    with db() as c:
        old=required_row(c,"users",u["id"])
        if not verify_password(body.current_password,old["password"]): raise HTTPException(400,"Current password is incorrect.")
        c.execute("UPDATE users SET password=? WHERE id=?",(hash_password(body.new_password),u["id"]))
        tok=hashlib.sha256(request.cookies["rp_session"].encode()).hexdigest()
        c.execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>?",(u["id"],tok))
    return {"ok":True}

@app.get("/api/catalog")
def catalog(u=Depends(current_user)):
    with db() as c:
        classes=[r for r in query(c,"SELECT * FROM classes ORDER BY name") if allowed_class(c,u,r["id"])]
        ids={r["id"] for r in classes}
        students=[r for r in query(c,"SELECT s.*,cl.name class_name FROM students s JOIN classes cl ON cl.id=s.class_id ORDER BY roll") if r["class_id"] in ids and (u["role"]!="student" or r["id"]==u["student_id"])]
        subjects=[r for r in query(c,"SELECT s.*,cl.name class_name FROM subjects s JOIN classes cl ON cl.id=s.class_id ORDER BY code") if r["class_id"] in ids and (u["role"]!="teacher" or r["id"]==u["subject_id"])]
        exams=[r for r in query(c,"SELECT e.*,cl.name class_name FROM exams e JOIN classes cl ON cl.id=e.class_id ORDER BY date DESC,id DESC") if r["class_id"] in ids and (u["role"]!="student" or (r["published"] and fetch(c,"SELECT 1 FROM marks WHERE exam_id=? AND student_id=?",(r["id"],u["student_id"]))))]
        teachers=query(c,"SELECT u.id,u.username,u.name,u.subject_id,s.name subject_name FROM users u LEFT JOIN subjects s ON s.id=u.subject_id WHERE role='teacher' ORDER BY u.name") if u["role"]=="admin" else []
        return dict(classes=classes,students=students,subjects=subjects,exams=exams,teachers=teachers)

@app.post("/api/classes")
def add_class(b:ClassInput,u=Depends(admin)):
    with db() as c: return {"id":safe_write(c,"INSERT INTO classes(name) VALUES (?)",(b.name.strip(),))}
@app.put("/api/classes/{id}")
def edit_class(id:int,b:ClassInput,u=Depends(admin)):
    with db() as c:
        required_row(c,"classes",id); safe_write(c,"UPDATE classes SET name=? WHERE id=?",(b.name.strip(),id))
    return {"ok":True}
@app.post("/api/students")
def add_student(b:StudentInput,u=Depends(admin)):
    if len(b.password)<8: raise HTTPException(400,"An initial password of at least 8 characters is required.")
    with db() as c:
        required_row(c,"classes",b.class_id)
        id=safe_write(c,"INSERT INTO students(roll,name,email,class_id) VALUES (?,?,?,?)",(b.roll.strip().upper(),b.name.strip(),b.email.strip(),b.class_id))
        safe_write(c,"INSERT INTO users(username,password,name,role,student_id) VALUES (?,?,?,?,?)",(b.roll.strip().lower(),hash_password(b.password),b.name.strip(),"student",id))
    return {"id":id}
@app.put("/api/students/{id}")
def edit_student(id:int,b:StudentInput,u=Depends(admin)):
    with db() as c:
        old=required_row(c,"students",id); required_row(c,"classes",b.class_id)
        if old["class_id"]!=b.class_id and fetch(c,"SELECT 1 FROM marks WHERE student_id=?",(id,)): raise HTTPException(400,"Cannot move a student with existing marks.")
        safe_write(c,"UPDATE students SET roll=?,name=?,email=?,class_id=? WHERE id=?",(b.roll.strip().upper(),b.name.strip(),b.email.strip(),b.class_id,id))
        # Preserve existing account username even when roll changes.
        c.execute("UPDATE users SET name=? WHERE student_id=?",(b.name.strip(),id))
        if b.password:
            if len(b.password)<8: raise HTTPException(400,"Password must contain at least 8 characters.")
            c.execute("UPDATE users SET password=? WHERE student_id=?",(hash_password(b.password),id))
            c.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE student_id=?)",(id,))
    return {"ok":True}
@app.post("/api/subjects")
def add_subject(b:SubjectInput,u=Depends(admin)):
    with db() as c:
        required_row(c,"classes",b.class_id)
        # Published results are frozen; adding subjects requires a new class or unpublishing exams.
        if fetch(c,"SELECT 1 FROM exams WHERE class_id=? AND published=1",(b.class_id,)): raise HTTPException(400,"Unpublish this class's exams before changing its subject roster.")
        return {"id":safe_write(c,"INSERT INTO subjects(code,name,credits,class_id) VALUES (?,?,?,?)",(b.code.strip().upper(),b.name.strip(),b.credits,b.class_id))}
@app.put("/api/subjects/{id}")
def edit_subject(id:int,b:SubjectInput,u=Depends(admin)):
    with db() as c:
        old=required_row(c,"subjects",id); required_row(c,"classes",b.class_id)
        if (old["class_id"]!=b.class_id or old["credits"]!=b.credits) and fetch(c,"SELECT 1 FROM marks WHERE subject_id=?",(id,)): raise HTTPException(400,"Cannot change class or credits after marks have been entered.")
        if old["class_id"]!=b.class_id and fetch(c,"SELECT 1 FROM exams WHERE published=1 AND class_id IN (?,?)",(old["class_id"],b.class_id)): raise HTTPException(400,"Unpublish affected examinations first.")
        safe_write(c,"UPDATE subjects SET code=?,name=?,credits=?,class_id=? WHERE id=?",(b.code.strip().upper(),b.name.strip(),b.credits,b.class_id,id))
    return {"ok":True}
@app.post("/api/teachers")
def add_teacher(b:TeacherInput,u=Depends(admin)):
    if len(b.password)<8: raise HTTPException(400,"Initial password must contain at least 8 characters.")
    with db() as c:
        required_row(c,"subjects",b.subject_id)
        return {"id":safe_write(c,"INSERT INTO users(username,password,name,role,subject_id) VALUES (?,?,?,?,?)",(b.username.strip().lower(),hash_password(b.password),b.name.strip(),"teacher",b.subject_id))}
@app.put("/api/teachers/{id}")
def edit_teacher(id:int,b:TeacherInput,u=Depends(admin)):
    with db() as c:
        old=required_row(c,"users",id)
        if old["role"]!="teacher":raise HTTPException(404,"Teacher not found.")
        required_row(c,"subjects",b.subject_id)
        safe_write(c,"UPDATE users SET username=?,name=?,subject_id=? WHERE id=?",(b.username.strip().lower(),b.name.strip(),b.subject_id,id))
        if b.password:
            if len(b.password)<8:raise HTTPException(400,"Password must contain at least 8 characters.")
            c.execute("UPDATE users SET password=? WHERE id=?",(hash_password(b.password),id))
            c.execute("DELETE FROM sessions WHERE user_id=?",(id,))
    return {"ok":True}
@app.post("/api/exams")
def add_exam(b:ExamInput,u=Depends(admin)):
    from datetime import date
    try: date.fromisoformat(b.date)
    except ValueError: raise HTTPException(400,"Invalid exam date.")
    with db() as c:
        required_row(c,"classes",b.class_id)
        return {"id":safe_write(c,"INSERT INTO exams(name,term,date,class_id) VALUES (?,?,?,?)",(b.name.strip(),b.term.strip(),b.date,b.class_id))}
@app.put("/api/exams/{id}")
def edit_exam(id:int,b:ExamInput,u=Depends(admin)):
    from datetime import date
    try: date.fromisoformat(b.date)
    except ValueError: raise HTTPException(400,"Invalid exam date.")
    with db() as c:
        old=required_row(c,"exams",id)
        required_row(c,"classes",b.class_id)
        if old["published"]: raise HTTPException(400,"Unpublish the exam before editing.")
        if old["class_id"]!=b.class_id and fetch(c,"SELECT 1 FROM marks WHERE exam_id=?",(id,)):raise HTTPException(400,"Cannot move an exam with recorded marks.")
        safe_write(c,"UPDATE exams SET name=?,term=?,date=?,class_id=? WHERE id=?",(b.name.strip(),b.term.strip(),b.date,b.class_id,id))
    return {"ok":True}

@app.post("/api/exams/{id}/publish")
def publish(id:int,u=Depends(admin)):
    with db() as c:
        e=required_row(c,"exams",id)
        if e["published"]:return {"ok":True}
        n=c.execute("SELECT COUNT(*) FROM students WHERE class_id=?",(e["class_id"],)).fetchone()[0]
        m=c.execute("SELECT COUNT(*) FROM subjects WHERE class_id=?",(e["class_id"],)).fetchone()[0]
        total=c.execute("SELECT COUNT(*) FROM marks WHERE exam_id=?",(id,)).fetchone()[0]
        if not n or not m or total!=n*m: raise HTTPException(400,f"Cannot publish: {total} of {n*m} marks entered. Add every required mark.")
        c.execute("UPDATE exams SET published=1 WHERE id=?",(id,))
    return {"ok":True}
@app.post("/api/exams/{id}/unpublish")
def unpublish(id:int,u=Depends(admin)):
    with db() as c:
        required_row(c,"exams",id); c.execute("UPDATE exams SET published=0 WHERE id=?",(id,))
    return {"ok":True}
@app.get("/api/marks/{exam_id}")
def get_marks(exam_id:int,u=Depends(staff)):
    with db() as c:
        e=required_row(c,"exams",exam_id)
        if not allowed_class(c,u,e["class_id"]):raise HTTPException(403,"Access denied.")
        return query(c,"SELECT * FROM marks WHERE exam_id=?"+(" AND subject_id=?" if u["role"]=="teacher" else ""), (exam_id,u["subject_id"]) if u["role"]=="teacher" else (exam_id,))
@app.post("/api/marks")
def save_marks(b:MarkBatch,u=Depends(staff)):
    with db() as c:
        e=required_row(c,"exams",b.exam_id)
        if e["published"]: raise HTTPException(400,"Published examinations are locked.")
        if not allowed_class(c,u,e["class_id"]):raise HTTPException(403,"Access denied.")
        for m in b.marks:
            s=required_row(c,"students",m.student_id); sub=required_row(c,"subjects",m.subject_id)
            if s["class_id"]!=e["class_id"] or sub["class_id"]!=e["class_id"]:raise HTTPException(400,"Student, subject and exam classes must match.")
            if u["role"]=="teacher" and u["subject_id"]!=m.subject_id:raise HTTPException(403,"You can only enter marks for your assigned subject.")
            c.execute("INSERT INTO marks VALUES (?,?,?,?) ON CONFLICT(student_id,subject_id,exam_id) DO UPDATE SET score=excluded.score",(m.student_id,m.subject_id,b.exam_id,m.score))
    return {"saved":len(b.marks)}

# Grading policy: percentage uses raw marks; GPA uses credit-weighted grade points.
def grade(score):
    for threshold,letter,gp in [(90,"A+",4),(85,"A",4),(80,"A-",3.7),(75,"B+",3.3),(70,"B",3),(65,"B-",2.7),(60,"C+",2.3),(55,"C",2),(50,"D",1)]:
        if score>=threshold:return letter,gp
    return "F",0

def results_for(c,e,only_student=None,subject_id=None):
    students=query(c,"SELECT * FROM students WHERE class_id=?"+(" AND id=?" if only_student else "")+" ORDER BY roll", (e["class_id"],only_student) if only_student else (e["class_id"],))
    if e["published"]:
        enrolled={r["student_id"] for r in query(c,"SELECT DISTINCT student_id FROM marks WHERE exam_id=?",(e["id"],))}
        students=[s for s in students if s["id"] in enrolled]
    subs=query(c,"SELECT * FROM subjects WHERE class_id=?"+(" AND id=?" if subject_id else "")+" ORDER BY code",(e["class_id"],subject_id) if subject_id else (e["class_id"],))
    scores={(r["student_id"],r["subject_id"]):r["score"] for r in query(c,"SELECT * FROM marks WHERE exam_id=?",(e["id"],))}
    rows=[]
    for s in students:
        details=[]
        for sub in subs:
            val=scores.get((s["id"],sub["id"]))
            g,gp=grade(val) if val is not None else ("—",None)
            details.append(dict(subject_id=sub["id"],code=sub["code"],name=sub["name"],credits=sub["credits"],score=val,grade=g,points=gp))
        vals=[d["score"] for d in details if d["score"] is not None]
        complete=bool(details) and len(vals)==len(details)
        percent=round(sum(vals)/len(vals),2) if vals else None
        gpa=round(sum(d["points"]*d["credits"] for d in details)/sum(d["credits"] for d in details),2) if complete else None
        status="Incomplete" if not complete else ("Pass" if all(v>=50 for v in vals) else "Fail")
        rows.append(dict(id=s["id"],roll=s["roll"],name=s["name"],details=details,percentage=percent,gpa=gpa,grade=grade(percent)[0] if complete else "—",status=status,rank=None))
    ranked=sorted([r for r in rows if r["gpa"] is not None],key=lambda r:(-r["percentage"],r["roll"]))
    for idx,r in enumerate(ranked):
        r["rank"]=ranked[idx-1]["rank"] if idx and r["percentage"]==ranked[idx-1]["percentage"] else idx+1
    return rows

@app.get("/api/results/{exam_id}")
def get_results(exam_id:int,u=Depends(current_user)):
    with db() as c:
        e=required_row(c,"exams",exam_id)
        if not allowed_class(c,u,e["class_id"]) or (u["role"]=="student" and (not e["published"] or not fetch(c,"SELECT 1 FROM marks WHERE exam_id=? AND student_id=?",(e["id"],u["student_id"])))):raise HTTPException(403,"Access denied.")
        rows=results_for(c,e,subject_id=u["subject_id"] if u["role"]=="teacher" else None)
        if u["role"]=="student": rows=[r for r in rows if r["id"]==u["student_id"]]
        return {"exam":e,"rows":rows}

@app.get("/api/dashboard")
def dashboard(u=Depends(current_user)):
    cat=catalog(u)
    with db() as c:
        latest=next((e for e in cat["exams"] if e["published"]),None)
        rows=results_for(c,latest,subject_id=u["subject_id"] if u["role"]=="teacher" else None) if latest else []
        if u["role"]=="student":rows=[r for r in rows if r["id"]==u["student_id"]]
        complete=[r for r in rows if r["gpa"] is not None]
        avg=round(sum(r["percentage"] for r in complete)/len(complete),1) if complete else None
        rate=round(100*sum(r["status"]=="Pass" for r in complete)/len(complete),1) if complete else None
        trend=[]
        for e in reversed(cat["exams"]):
            if not e["published"] or (latest and e["class_id"]!=latest["class_id"]):continue
            rr=results_for(c,e,subject_id=u["subject_id"] if u["role"]=="teacher" else None)
            if u["role"]=="student":rr=[r for r in rr if r["id"]==u["student_id"]]
            values=[r["percentage"] for r in rr if r["gpa"] is not None]
            if values:trend.append(dict(name=e["name"],date=e["date"],average=round(sum(values)/len(values),1),gpa=round(sum(r["gpa"] for r in rr if r["gpa"] is not None)/len(values),2)))
        subjects=[]
        if rows:
            for d in rows[0]["details"]:
                values=[x["score"] for r in rows for x in r["details"] if x["subject_id"]==d["subject_id"] and x["score"] is not None]
                if values:subjects.append({"name":d["name"],"average":round(sum(values)/len(values),1)})
        insights=[]
        for r in rows:
            if r["gpa"] is None:continue
            weak=[d["name"] for d in r["details"] if d["score"]<60]
            if weak:insights.append({"student":r["name"],"roll":r["roll"],"level":"High" if r["status"]=="Fail" else "Moderate","reason":"Below 60% in "+", ".join(weak),"action":"Review foundational topics and arrange targeted practice."})
        return {"counts":{"students":len(cat["students"]),"classes":len(cat["classes"]),"subjects":len(cat["subjects"]),"exams":len(cat["exams"])},"latest":latest,"average":avg,"pass_rate":rate,"trend":trend,"subject_averages":subjects,"results":rows,"insights":insights}

def export_access(c,u,exam_id,student_id=None):
    e=required_row(c,"exams",exam_id)
    if not allowed_class(c,u,e["class_id"]):raise HTTPException(403,"Access denied.")
    if u["role"]=="student" and (not e["published"] or student_id!=u["student_id"] or not fetch(c,"SELECT 1 FROM marks WHERE exam_id=? AND student_id=?",(exam_id,student_id))):raise HTTPException(403,"Access denied.")
    if u["role"]=="teacher" and student_id is not None:raise HTTPException(403,"Full student report cards require admin or student access.")
    return e

@app.get("/api/export/report/{exam_id}/{student_id}")
def report(exam_id:int,student_id:int,u=Depends(current_user)):
    with db() as c:
        e=export_access(c,u,exam_id,student_id)
        rows=results_for(c,e,only_student=student_id)
        if not rows:raise HTTPException(404,"Student not found in this exam.")
        r=rows[0]; cl=required_row(c,"classes",e["class_id"])
    out=io.BytesIO(); p=canvas.Canvas(out,pagesize=A4)
    w,h=A4
    def heading():
        p.setFillColorRGB(.055,.12,.20); p.rect(0,h-115,w,115,fill=1,stroke=0)
        p.setFillColorRGB(1,1,1); p.setFont("Helvetica-Bold",25);p.drawString(45,h-50,"ResultPro")
        p.setFont("Helvetica",12);p.drawString(45,h-75,"Academic performance report" if e["published"] else "DRAFT - Academic performance report")
        p.setFillColorRGB(.08,.13,.20)
    heading(); p.setFont("Helvetica-Bold",17);p.drawString(45,h-145,r["name"])
    p.setFont("Helvetica",11);p.drawString(45,h-165,f'{r["roll"]} | {cl["name"]}')
    p.drawString(45,h-183,f'{e["name"]} | {e["term"]} | {e["date"]}')
    y=h-225
    def table_header(y):
        p.setFillColorRGB(.90,.94,.95);p.rect(45,y-8,w-90,28,fill=1,stroke=0)
        p.setFillColorRGB(.08,.13,.20);p.setFont("Helvetica-Bold",10)
        for x,label in [(55,"Subject"),(325,"Credits"),(390,"Marks / 100"),(485,"Grade")]:p.drawString(x,y,label)
    table_header(y); y-=28
    for d in r["details"]:
        if y<100: p.showPage();heading();y=h-155;table_header(y);y-=28
        p.setFont("Helvetica",10);p.drawString(55,y,(d["code"]+" "+d["name"])[:46]);p.drawString(340,y,str(d["credits"]));p.drawString(410,y,str(d["score"] if d["score"] is not None else "N/A"));p.drawString(495,y,d["grade"]);y-=25
    if y<110:p.showPage();heading();y=h-155
    p.setFont("Helvetica-Bold",12);p.drawString(45,y-15,f'Percentage: {r["percentage"] if r["percentage"] is not None else "N/A"}%   GPA: {r["gpa"] if r["gpa"] is not None else "N/A"} / 4.0')
    p.drawString(45,y-36,f'Result: {r["status"]}');p.setFont("Helvetica",9);p.drawString(45,45,"Generated by ResultPro AI | Demo grading policy")
    p.save();out.seek(0)
    return StreamingResponse(out,media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="result_{exam_id}_{student_id}.pdf"'})

@app.get("/api/export/excel/{exam_id}")
def excel(exam_id:int,u=Depends(staff)):
    with db() as c:
        e=export_access(c,u,exam_id)
        rows=results_for(c,e,subject_id=u["subject_id"] if u["role"]=="teacher" else None)
    wb=Workbook(); ws=wb.active;ws.title="Results"
    ws.append(["Roll","Student","Percentage","GPA","Grade","Status","Rank"]+([d["name"] for d in rows[0]["details"]] if rows else []))
    for r in rows:ws.append([r["roll"],r["name"],r["percentage"],r["gpa"],r["grade"],r["status"],r["rank"]]+[d["score"] for d in r["details"]])
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value,str) and cell.value.startswith(("=","+","-","@")):cell.data_type="s"
    for cell in ws[1]:cell.font=Font(bold=True,color="FFFFFF");cell.fill=PatternFill("solid",fgColor="143A46")
    ws.freeze_panes="C2"
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width=min(42,max(15,max(len(str(x.value or "")) for x in col)+3))
    out=io.BytesIO();wb.save(out);out.seek(0)
    return StreamingResponse(out,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":f'attachment; filename="results_{exam_id}.xlsx"'})

@app.get("/api/health")
def health():return {"status":"ok"}
@app.get("/")
def index():return FileResponse(ROOT/"static"/"index.html")
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
