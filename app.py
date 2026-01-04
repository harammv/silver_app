from flask import Flask, render_template, request, redirect, url_for, session
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import timedelta

app = Flask(__name__)
app.secret_key = "은빛관리자비밀키"  # 세션용 키
app.permanent_session_lifetime = timedelta(days=1)  # 로그인 유지 기간

# Firebase 초기화
cred = credentials.Certificate("firebase_key.json")
firebase_admin.initialize_app(cred)
db = firestore.client()

# 관리자 비밀번호
ADMIN_PASSWORD = "4357"  # 여기에 원하는 비밀번호 넣기

# =========================
# 메인 페이지
# =========================
@app.route("/")
def home():
    posts = []
    posts_ref = db.collection("posts").order_by("created_at", direction=firestore.Query.DESCENDING)
    for doc in posts_ref.stream():
        post = doc.to_dict()
        post["id"] = doc.id

        # 댓글 불러오기
        comments_ref = db.collection("posts").document(doc.id).collection("comments").order_by("created_at", direction=firestore.Query.ASCENDING)
        post["comments"] = [c.to_dict() | {"id": c.id} for c in comments_ref.stream()]
        posts.append(post)
    return render_template("index.html", posts=posts)

# =========================
# 게시글 작성
# =========================
@app.route("/submit", methods=["POST"])
def submit():
    nickname = request.form["nickname"]
    content = request.form["content"]
    db.collection("posts").add({
        "nickname": nickname,
        "content": content,
        "created_at": firestore.SERVER_TIMESTAMP
    })
    return redirect(url_for("home"))

# =========================
# 댓글 작성
# =========================
@app.route("/comment/<post_id>", methods=["POST"])
def comment(post_id):
    nickname = request.form["nickname"]
    content = request.form["content"]
    db.collection("posts").document(post_id).collection("comments").add({
        "nickname": nickname,
        "content": content,
        "created_at": firestore.SERVER_TIMESTAMP
    })
    return redirect(url_for("home"))

# =========================
# 게시글 삭제 요청
# =========================
@app.route("/request-delete/<post_id>", methods=["POST"])
def request_delete(post_id):
    nickname = request.form["nickname"]
    reason = request.form["reason"]
    db.collection("delete_requests").add({
        "post_id": post_id,
        "nickname": nickname,
        "reason": reason,
        "created_at": firestore.SERVER_TIMESTAMP
    })
    return redirect(url_for("home"))

# =========================
# 댓글 삭제 요청
# =========================
@app.route("/request-comment-delete/<post_id>/<comment_id>", methods=["POST"])
def request_comment_delete(post_id, comment_id):
    nickname = request.form["nickname"]
    reason = request.form["reason"]
    db.collection("delete_requests").add({
        "post_id": post_id,
        "comment_id": comment_id,
        "nickname": nickname,
        "reason": reason,
        "created_at": firestore.SERVER_TIMESTAMP
    })
    return redirect(url_for("home"))

# =========================
# 관리자 로그인
# =========================
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        password = request.form["password"]
        if password == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            return redirect(url_for("admin"))
        else:
            return render_template("admin_login.html", error="비밀번호가 틀렸습니다.")
    return render_template("admin_login.html")

# =========================
# 관리자 로그아웃
# =========================
@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("home"))

# =========================
# 관리자 페이지
# =========================
@app.route("/admin")
def admin():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    posts = []
    posts_ref = db.collection("posts").order_by("created_at", direction=firestore.Query.DESCENDING)
    for doc in posts_ref.stream():
        post = doc.to_dict()
        post["id"] = doc.id
        comments_ref = db.collection("posts").document(doc.id).collection("comments").order_by("created_at", direction=firestore.Query.ASCENDING)
        post["comments"] = [c.to_dict() | {"id": c.id} for c in comments_ref.stream()]
        posts.append(post)

    delete_requests = [d.to_dict() | {"id": d.id} for d in db.collection("delete_requests").order_by("created_at").stream()]
    reports = [r.to_dict() | {"id": r.id} for r in db.collection("reports").order_by("created_at").stream()]

    return render_template("admin.html", posts=posts, delete_requests=delete_requests, reports=reports)

# =========================
# 관리자 게시글/댓글 삭제
# =========================
@app.route("/admin/delete/post/<post_id>", methods=["POST"])
def admin_delete_post(post_id):
    # 게시글 삭제
    db.collection("posts").document(post_id).delete()
    # 댓글 삭제
    comments_ref = db.collection("posts").document(post_id).collection("comments")
    for c in comments_ref.stream():
        c.reference.delete()
    # 관련 삭제 요청 삭제
    dr_ref = db.collection("delete_requests").where("post_id", "==", post_id)
    for dr in dr_ref.stream():
        dr.reference.delete()
    # 관련 신고 삭제
    r_ref = db.collection("reports").where("post_id", "==", post_id)
    for r in r_ref.stream():
        r.reference.delete()
    return redirect(url_for("admin"))

@app.route("/admin/delete/comment/<post_id>/<comment_id>", methods=["POST"])
def admin_delete_comment(post_id, comment_id):
    db.collection("posts").document(post_id).collection("comments").document(comment_id).delete()
    dr_ref = db.collection("delete_requests").where("comment_id", "==", comment_id)
    for dr in dr_ref.stream():
        dr.reference.delete()
    return redirect(url_for("admin"))

# =========================
# 신고 접수
# =========================
@app.route("/report/post/<post_id>", methods=["POST"])
def report_post(post_id):
    reason = request.form["reason"]
    db.collection("reports").add({
        "type": "post",
        "post_id": post_id,
        "reason": reason,
        "created_at": firestore.SERVER_TIMESTAMP
    })
    return redirect(url_for("home"))

@app.route("/report/comment/<post_id>/<comment_id>", methods=["POST"])
def report_comment(post_id, comment_id):
    reason = request.form["reason"]
    db.collection("reports").add({
        "type": "comment",
        "post_id": post_id,
        "comment_id": comment_id,
        "reason": reason,
        "created_at": firestore.SERVER_TIMESTAMP
    })
    return redirect(url_for("home"))

# =========================
# 서버 실행
# =========================
if __name__ == "__main__":
    app.run(debug=True)
