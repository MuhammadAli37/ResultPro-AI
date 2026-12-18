"""Isolated API integration tests. Run: python -m unittest discover -s tests -v"""
import os, tempfile, unittest, sys
from pathlib import Path
import importlib
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import io

temp=tempfile.TemporaryDirectory()
os.environ["RESULTPRO_DB"]=str(Path(temp.name)/"test.db")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
def login(role):
    c=TestClient(app.app)
    assert c.post("/api/login",json={"username":role,"password":role.capitalize()+"@123"}).status_code==200
    return c
class TestResultPro(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin=login("admin");cls.teacher=login("teacher");cls.student=login("student")
    def test_01_authentication(self):
        c=TestClient(app.app)
        self.assertEqual(c.get("/api/catalog").status_code,401)
        self.assertEqual(c.post("/api/login",json={"username":"admin","password":"incorrect"}).status_code,401)
        self.assertEqual(self.admin.get("/api/me").json()["role"],"admin")
        self.assertEqual(self.student.get("/api/me").json()["role"],"student")
    def test_02_catalog_role_scope(self):
        a=self.admin.get("/api/catalog").json()
        t=self.teacher.get("/api/catalog").json()
        s=self.student.get("/api/catalog").json()
        self.assertEqual(len(a["students"]),10)
        self.assertEqual(len(t["subjects"]),1)
        self.assertEqual(len(t["classes"]),1)
        self.assertEqual(len(s["students"]),1)
        self.assertTrue(all(e["published"] for e in s["exams"]))
        self.assertEqual(self.student.post("/api/classes",json={"name":"No"}).status_code,403)
    def test_03_grading(self):
        for score,letter,gp in [(90,"A+",4),(85,"A",4),(80,"A-",3.7),(75,"B+",3.3),(70,"B",3),(65,"B-",2.7),(60,"C+",2.3),(55,"C",2),(50,"D",1),(49,"F",0)]:
            self.assertEqual(app.grade(score),(letter,gp))
        r=self.admin.get("/api/results/3").json()["rows"][0]
        self.assertAlmostEqual(r["percentage"],sum(d["score"] for d in r["details"])/len(r["details"]),places=2)
        self.assertAlmostEqual(r["gpa"],sum(d["points"]*d["credits"] for d in r["details"])/sum(d["credits"] for d in r["details"]),places=2)
    def test_04_privacy(self):
        self.assertEqual(self.student.get("/api/marks/3").status_code,403)
        self.assertEqual(self.student.get("/api/results/4").status_code,403)
        self.assertEqual(len(self.student.get("/api/results/3").json()["rows"]),1)
        self.assertEqual(self.student.get("/api/export/report/3/2").status_code,403)
        self.assertEqual(self.student.get("/api/export/excel/3").status_code,403)
        self.assertEqual(self.teacher.get("/api/export/report/3/1").status_code,403)
        self.assertEqual(len(self.teacher.get("/api/results/3").json()["rows"][0]["details"]),1)
    def test_05_report_downloads(self):
        p=self.student.get("/api/export/report/3/1")
        self.assertEqual(p.status_code,200); self.assertTrue(p.content.startswith(b"%PDF"))
        x=self.admin.get("/api/export/excel/3")
        self.assertEqual(x.status_code,200)
        wb=load_workbook(io.BytesIO(x.content));self.assertEqual(wb.active["A1"].value,"Roll")
        self.assertEqual(wb.active.max_row,9)
    def test_06_lock_and_validation(self):
        self.assertEqual(self.admin.post("/api/marks",json={"exam_id":3,"marks":[{"student_id":1,"subject_id":1,"score":89}]}).status_code,400)
        self.assertEqual(self.admin.post("/api/marks",json={"exam_id":4,"marks":[{"student_id":9,"subject_id":5,"score":101}]}).status_code,422)
        self.assertEqual(self.admin.post("/api/marks",json={"exam_id":4,"marks":[{"student_id":1,"subject_id":5,"score":89}]}).status_code,400)
        self.assertEqual(self.teacher.post("/api/marks",json={"exam_id":4,"marks":[{"student_id":9,"subject_id":5,"score":89}]}).status_code,403)
    def test_07_admin_workflow(self):
        a=self.admin
        cl=a.post("/api/classes",json={"name":"QA Class"}).json()["id"]
        s=a.post("/api/students",json={"roll":"QA-001","name":"QA Student","class_id":cl,"password":"Test@123"}).json()["id"]
        sub=a.post("/api/subjects",json={"code":"QA1","name":"Testing","credits":4,"class_id":cl}).json()["id"]
        t=a.post("/api/teachers",json={"username":"qateacher","name":"QA Teacher","subject_id":sub,"password":"Test@123"}).json()["id"]
        e=a.post("/api/exams",json={"name":"QA Exam","term":"QA Term","date":"2026-12-18","class_id":cl}).json()["id"]
        self.assertEqual(a.post(f"/api/exams/{e}/publish").status_code,400)
        self.assertEqual(a.put(f"/api/classes/{cl}",json={"name":"QA Updated"}).status_code,200)
        self.assertEqual(a.put(f"/api/students/{s}",json={"roll":"QA-001","name":"QA Student Updated","class_id":cl}).status_code,200)
        self.assertEqual(a.put(f"/api/subjects/{sub}",json={"code":"QA1","name":"QA Testing","credits":4,"class_id":cl}).status_code,200)
        self.assertEqual(a.put(f"/api/teachers/{t}",json={"username":"qateacher","name":"QA Teacher Updated","subject_id":sub}).status_code,200)
        self.assertEqual(a.put(f"/api/exams/{e}",json={"name":"QA Exam Final","term":"QA Term","date":"2026-12-18","class_id":cl}).status_code,200)
        tc=TestClient(app.app);self.assertEqual(tc.post("/api/login",json={"username":"qateacher","password":"Test@123"}).status_code,200)
        self.assertEqual(tc.post("/api/marks",json={"exam_id":e,"marks":[{"student_id":s,"subject_id":sub,"score":84}]}).status_code,200)
        self.assertEqual(a.post(f"/api/exams/{e}/publish").status_code,200)
        sc=TestClient(app.app); self.assertEqual(sc.post("/api/login",json={"username":"qa-001","password":"Test@123"}).status_code,200)
        self.assertEqual(sc.get(f"/api/results/{e}").json()["rows"][0]["grade"],"A-")
        self.assertEqual(sc.get(f"/api/export/report/{e}/{s}").status_code,200)
        self.assertEqual(a.post(f"/api/exams/{e}/unpublish").status_code,200)
        self.assertEqual(sc.get(f"/api/results/{e}").status_code,403)
    def test_08_dashboard(self):
        for c in (self.admin,self.teacher,self.student):
            d=c.get("/api/dashboard")
            self.assertEqual(d.status_code,200)
            self.assertIn("insights",d.json())
            self.assertIn("trend",d.json())
    def test_09_password_logout(self):
        c=login("student")
        self.assertEqual(c.post("/api/password",json={"current_password":"bad","new_password":"Changed@123"}).status_code,400)
        self.assertEqual(c.post("/api/password",json={"current_password":"Student@123","new_password":"Changed@123"}).status_code,200)
        self.assertEqual(c.post("/api/logout").status_code,200)
        self.assertEqual(c.get("/api/me").status_code,401)
        self.assertEqual(c.post("/api/login",json={"username":"student","password":"Changed@123"}).status_code,200)
        self.assertEqual(c.post("/api/password",json={"current_password":"Changed@123","new_password":"Student@123"}).status_code,200)
    def test_10_static_and_origin(self):
        self.assertIn("ResultPro AI",self.admin.get("/").text)
        self.assertEqual(self.admin.get("/static/app.js").status_code,200)
        self.assertEqual(self.admin.get("/static/style.css").status_code,200)
        self.assertEqual(self.admin.post("/api/classes",headers={"Origin":"https://other.invalid"},json={"name":"Blocked"}).status_code,403)
        self.assertEqual(self.admin.get("/api/catalog").headers["cache-control"],"no-store")
    def test_11_published_roster_snapshot(self):
        old=self.admin.get("/api/results/3").json()["rows"]
        r=self.admin.post("/api/students",json={"roll":"QA-SNAPSHOT","name":"New Student","class_id":1,"password":"Test@123"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(self.admin.get("/api/results/3").json()["rows"],old)
        c=TestClient(app.app)
        self.assertEqual(c.post("/api/login",json={"username":"qa-snapshot","password":"Test@123"}).status_code,200)
        self.assertEqual(c.get("/api/catalog").json()["exams"],[])
        self.assertEqual(c.get("/api/results/3").status_code,403)
if __name__=="__main__":unittest.main()

