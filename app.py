
import streamlit as st
import extra_streamlit_components as stx
import psycopg2
import hashlib
import secrets
import csv
from contextlib import contextmanager
from datetime import datetime, timedelta
from io import BytesIO, StringIO
from pypdf import PdfReader
from docx import Document
from pptx import Presentation
from ai_search import search_text

# إعدادات المنصة
st.set_page_config(
    page_title="AI University Brain",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

DATABASE_URL = st.secrets["DATABASE_URL"]
cookie_manager = stx.CookieManager(key="auth_cookie_manager")
ADMIN_EMAIL = "b6927572@gmail.com"


class DatabaseConnection:
    def __init__(self, connection):
        self.connection = connection
        self.cursor = connection.cursor()

    def execute(self, query, params=()):
        query = query.replace("?", "%s")
        self.cursor.execute(query, params)
        return self.cursor

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.cursor.close()
        self.connection.close()


@contextmanager
def get_connection():
    raw_conn = psycopg2.connect(DATABASE_URL)
    conn = DatabaseConnection(raw_conn)

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id BIGSERIAL PRIMARY KEY,
                username TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student'
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS lectures (
                id BIGSERIAL PRIMARY KEY,
                title TEXT NOT NULL,
                university TEXT,
                department TEXT,
                stage TEXT,
                subject TEXT,
                doctor TEXT,
                content TEXT,
                upload_date TEXT,
                file_data BYTEA,
                file_type TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS login_sessions (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id)
                REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            ALTER TABLE lectures
            ADD COLUMN IF NOT EXISTS file_data BYTEA
        """)

        conn.execute("""
            ALTER TABLE lectures
            ADD COLUMN IF NOT EXISTS file_type TEXT
        """)

        conn.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS username TEXT
        """)

        conn.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS email TEXT
        """)

        conn.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS password_hash TEXT
        """)

        conn.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS salt TEXT
        """)

        conn.execute("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS role TEXT DEFAULT 'student'
        """)


# تنسيق الصفحة
st.markdown(
    """
    <style>
    .stApp, .stApp label, .stApp p, .stApp h1, .stApp h2, .stApp h3,
    .stTabs button, .stTextInput input, .stMarkdown {
        color: #000000 !important;
    }
    .stTextInput input {
        background-color: #FFFFFF !important;
        border: 1px solid #999999 !important;
    }
    .stApp {
        background: #F4F7FC;
        color: #172554;
        direction: rtl;
    }
    [data-testid="stSidebar"] {
        background: #102A56;
    }
    [data-testid="stSidebar"] * {
        color: white;
    }
    h1, h2, h3 {
        color: #163B70;
        font-weight: 800;
    }
    .stButton > button {
        background: linear-gradient(90deg, #2457A7, #477DE0);
        color: white;
        border: none;
        border-radius: 12px;
        padding: 10px 22px;
        font-weight: bold;
    }
    .stButton > button:hover {
        background: #173F7A;
        color: white;
        border: none;
    }
    .stTextInput input,
    .stSelectbox div[data-baseweb="select"] {
        border-radius: 10px;
    }
    [data-testid="stMetric"] {
        background: white;
        padding: 18px;
        border-radius: 14px;
        border: 1px solid #E0E8F5;
    }
    [data-testid="stExpander"] {
        background: white;
        border-radius: 12px;
        border: 1px solid #DCE6F5;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# تشفير كلمة المرور
def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        200000
    ).hex()


# إنشاء حساب
def register_user(username, email, password, role="student"):
    salt = secrets.token_hex(16)
    password_hash = hash_password(password, salt)

    try:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO users
                (username, email, password_hash, salt, role)
                VALUES (?, ?, ?, ?, ?)
                """,
                (username, email, password_hash, salt, role),
            )
        return True

    except psycopg2.IntegrityError:
        return False


# تسجيل الدخول
def login_user(email, password):
    with get_connection() as conn:
        user = conn.execute(
            """
            SELECT id, username, email, password_hash, salt, role
            FROM users
            WHERE email = ?
            """,
            (email,),
        ).fetchone()

    if user:
        entered_hash = hash_password(password, user[4])

        if secrets.compare_digest(user[3], entered_hash):
            return {
                "id": user[0],
                "username": user[1],
                "email": user[2],
                "role": user[5],
            }

    return None


# قراءة الملفات واستخراج النص
def extract_text(uploaded_file):
    file_type = uploaded_file.name.rsplit(".", 1)[-1].lower()
    file_bytes = uploaded_file.getvalue()

    if file_type == "txt":
        return file_bytes.decode("utf-8", errors="replace")

    if file_type == "pdf":
        pdf = PdfReader(BytesIO(file_bytes))
        return "\n".join(
            page.extract_text() or "" for page in pdf.pages
        )

    if file_type == "docx":
        doc = Document(BytesIO(file_bytes))
        return "\n".join(
            paragraph.text for paragraph in doc.paragraphs
        )

    if file_type == "pptx":
        presentation = Presentation(BytesIO(file_bytes))
        return "\n".join(
            shape.text
            for slide in presentation.slides
            for shape in slide.shapes
            if shape.has_text_frame
        )

    if file_type == "csv":
        content = file_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.reader(StringIO(content))
        return "\n".join(" | ".join(row) for row in reader)

    return ""

# البحث في المحاضرات
def search_lectures(question):
    with get_connection() as conn:
        lectures = conn.execute(
            """
            SELECT title, subject, doctor, content,
                   file_data, file_type, id
            FROM lectures
            """
        ).fetchall()

    results = []
    query = question.strip().lower()

    for lecture in lectures:
        title = (lecture[0] or "").lower()
        subject = (lecture[1] or "").lower()
        content = lecture[3] or ""

        result_data = {
            "title": lecture[0],
            "subject": lecture[1],
            "doctor": lecture[2],
            "content": content,
            "score": 0,
            "file_data": lecture[4],
            "file_type": lecture[5],
            "id": lecture[6],
        }

        if query in title or query in subject:
            result_data["score"] = 1.0
            results.append(result_data)
            continue

        matches = search_text(question, content, top_k=1)

        if matches:
            result_data["content"] = matches[0]["text"]
            result_data["score"] = matches[0]["score"]
            results.append(result_data)

    results.sort(key=lambda item: item["score"], reverse=True)
    return results

        # البحث باسم المحاضرة أو المادة
            if query in title or query in subject:
            result_data["score"] = 1.0
            results.append(result_data)
            continue

        # البحث داخل محتوى المحاضرة
        if content.strip():
            matches = search_text(question, content, top_k=1)

            if matches:
                result_data["content"] = matches[0]["text"]
                result_data["score"] = matches[0]["score"]
                results.append(result_data)

    results.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return results[:5]


# إنشاء جلسة تسجيل الدخول
def create_login_session(user_id):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    now = datetime.now()
    expires = now + timedelta(days=30)

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO login_sessions
            (user_id, token_hash, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, token_hash, expires.isoformat(), now.isoformat()),
        )

    return token


# التحقق من جلسة تسجيل الدخول
def get_login_session(token):
    if not token:
        return None

    token_hash = hashlib.sha256(token.encode()).hexdigest()

    with get_connection() as conn:
        session = conn.execute(
            """
            SELECT users.id, users.username, users.email, users.role
            FROM login_sessions
            JOIN users ON users.id = login_sessions.user_id
            WHERE login_sessions.token_hash = ?
            AND login_sessions.expires_at > ?
            """,
            (token_hash, datetime.now().isoformat()),
        ).fetchone()

    if session:
        return {
            "id": session[0],
            "username": session[1],
            "email": session[2],
            "role": session[3],
        }

    return None


# تشغيل قاعدة البيانات
initialize_database()


# إنشاء حساب الأدمن
def create_admin_account():
    admin_password = st.secrets.get("ADMIN_PASSWORD", "")

    if not admin_password:
        return

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (ADMIN_EMAIL,),
        ).fetchone()

        if not existing:
            salt = secrets.token_hex(16)
            password_hash = hash_password(admin_password, salt)

            conn.execute(
                """
                INSERT INTO users
                (username, email, password_hash, salt, role)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("Admin", ADMIN_EMAIL, password_hash, salt, "admin"),
            )


try:
    create_admin_account()
except Exception as error:
    st.error(f"خطأ إعداد الأدمن: {error}")


# واجهة المنصة
st.title("🎓 AI University Brain")
st.caption("منصة المعرفة الذكية للجامعة")
st.divider()


# حالة المستخدم
if "user" not in st.session_state:
    st.session_state.user = None


if st.session_state.user is None:
    saved_token = cookie_manager.get("auth_token")
    restored_user = get_login_session(saved_token)

    if restored_user:
        st.session_state.user = restored_user


# صفحة الدخول والتسجيل
if st.session_state.user is None:

    st.markdown(
        """
        <div style="text-align:center; padding:35px 10px 20px;">
            <div style="font-size:55px;">🎓</div>
            <h1 style="color:#163B70; font-size:36px;">
                AI University Brain
            </h1>
            <p style="color:#64748B; font-size:17px;">
                منصتك الذكية لإدارة المحاضرات والبحث العلمي
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    space1, center, space2 = st.columns([1, 2, 1])

    with center:
        st.markdown(
            """
            <div style="background:white; padding:12px;
                        border-radius:16px; text-align:center;
                        border:1px solid #DCE6F5; margin-bottom:15px;">
                <h3 style="color:#163B70;">مرحباً بك 👋</h3>
                <p style="color:#64748B;">
                    سجّل دخولك أو أنشئ حساباً جديداً للمتابعة
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        login_tab, register_tab = st.tabs(
            ["🔐 تسجيل الدخول", "📝 إنشاء حساب جديد"]
        )

        with login_tab:
            st.subheader("أهلاً بعودتك")

            email = st.text_input(
                "البريد الإلكتروني",
                key="login_email"
            )

            password = st.text_input(
                "كلمة المرور",
                type="password",
                key="login_password"
            )

            if st.button("دخول إلى المنصة", use_container_width=True):
                user = login_user(email.strip().lower(), password)

                if user:
                    token = create_login_session(user["id"])

                    cookie_manager.set(
                        "auth_token",
                        token,
                        expires_at=datetime.now() + timedelta(days=30),
                    )

                    st.session_state.user = user
                    st.rerun()

                else:
                    st.error(
                        "البريد الإلكتروني أو كلمة المرور غير صحيحة"
                    )

        with register_tab:
            st.subheader("إنشاء حساب طالب")

            new_username = st.text_input(
                "الاسم",
                key="register_username"
            )

            new_email = st.text_input(
                "البريد الإلكتروني",
                key="register_email"
            )

            new_password = st.text_input(
                "كلمة المرور",
                type="password",
                key="register_password"
            )

            confirm_password = st.text_input(
                "تأكيد كلمة المرور",
                type="password",
                key="confirm_password"
            )

            if st.button("إنشاء الحساب", use_container_width=True):

                if (
                    not new_username.strip()
                    or not new_email.strip()
                    or not new_password
                ):
                    st.warning("يرجى ملء جميع الحقول")

                elif new_password != confirm_password:
                    st.error("كلمتا المرور غير متطابقتين")

                elif len(new_password) < 6:
                    st.warning(
                        "يجب أن تكون كلمة المرور 6 أحرف على الأقل"
                    )

                else:
                    created = register_user(
                        new_username.strip(),
                        new_email.strip().lower(),
                        new_password
                    )

                    if created:
                        st.success(
                            "تم إنشاء الحساب بنجاح. يمكنك تسجيل الدخول الآن"
                        )
                    else:
                        st.error("هذا البريد الإلكتروني مستخدم مسبقاً")


# لوحة المستخدم
else:
    user = st.session_state.user

    st.success(f"أهلاً بك، {user['username']}")

    role_names = {
        "admin": "أدمن",
        "student": "طالب",
        "doctor": "دكتور"
    }

    st.write(
        "نوع الحساب:",
        role_names.get(user["role"], "مستخدم")
    )

    # تسجيل الخروج
    if st.button("تسجيل الخروج"):

        try:
            cookie_manager.delete("auth_token")
        except KeyError:
            pass

        with get_connection() as conn:
            conn.execute(
                "DELETE FROM login_sessions WHERE user_id = ?",
                (user["id"],)
            )

        st.session_state.user = None
        st.rerun()

    # لوحة الأدمن
    if user["role"] == "admin":
        st.divider()
        st.header("🛠️ لوحة تحكم الأدمن")
        st.success("أنت مسؤول المنصة")

        with get_connection() as conn:
            users_count = conn.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]

            lectures_count = conn.execute(
                "SELECT COUNT(*) FROM lectures"
            ).fetchone()[0]

            managed_users = conn.execute(
                """
                SELECT id, username, email, role
                FROM users
                WHERE role IN ('student', 'doctor')
                ORDER BY id
                """
            ).fetchall()

        col1, col2 = st.columns(2)

        col1.metric("عدد المستخدمين", users_count)
        col2.metric("عدد المحاضرات", lectures_count)

        st.divider()
        st.subheader("👥 إدارة صلاحيات المستخدمين")

        if managed_users:
            selected_user = st.selectbox(
                "اختر المستخدم",
                managed_users,
                format_func=lambda row: (
                    f"{row[1]} - {row[2]} "
                    f"({'طالب' if row[3] == 'student' else 'دكتور'})"
                ),
            )

            new_role = st.selectbox(
                "الصلاحية الجديدة",
                ["student", "doctor"],
                format_func=lambda role: (
                    "طالب" if role == "student" else "دكتور"
                ),
            )

            if st.button("حفظ تغيير الصلاحية"):
                with get_connection() as conn:
                    conn.execute(
                        "UPDATE users SET role = ? WHERE id = ?",
                        (new_role, selected_user[0]),
                    )

                st.success("تم تغيير الصلاحية بنجاح")
                st.rerun()

        else:
            st.info("لا يوجد مستخدمون لإدارة صلاحياتهم")

        st.divider()

    # البحث الذكي في المحاضرات
    st.subheader("🔎 البحث الذكي في المحاضرات")

    question = st.text_input(
        "اكتب اسم المحاضرة أو سؤالاً عن محتواها"
    )

    if st.button("بحث"):

        if question.strip():
            try:
                results = search_lectures(question.strip())

                if results:
                    for index, result in enumerate(results):

                        with st.expander(result["title"]):

                            st.write("المادة:", result["subject"])
                            st.write("الدكتور:", result["doctor"])

                            st.write(
                                "درجة التشابه:",
                                round(result["score"], 3)
                            )

                            st.write(result["content"])

                            if result["file_data"]:
                                st.download_button(
                                    "📥 تنزيل المحاضرة",
                                    data=bytes(result["file_data"]),
                                    file_name=result["title"],
                                    mime="application/octet-stream",
                                    key=f"download_{result['id']}_{index}"
                                )

                else:
                    st.warning("لم يتم العثور على نتائج")

            except Exception as error:
                st.error(f"حدث خطأ أثناء البحث: {error}")

        else:
            st.warning("اكتب اسم المحاضرة أو سؤالك أولاً")

    # رفع المحاضرات للدكتور
    if user["role"] == "doctor":
        st.divider()
        st.subheader("📤 رفع محاضرة")

        uploaded_file = st.file_uploader(
            "اختر ملف المحاضرة",
            type=["pdf", "docx", "txt", "pptx", "csv"]
        )

        university = st.text_input(
            "الجامعة",
            value="University of the Future"
        )

        department = st.text_input("القسم")
        stage = st.text_input("المرحلة")
        subject = st.text_input("المادة")

        if st.button("رفع وحفظ المحاضرة"):

            if (
                uploaded_file
                and department.strip()
                and stage.strip()
                and subject.strip()
            ):
                try:
                    content = extract_text(uploaded_file)
                    file_data = uploaded_file.getvalue()
                    file_type = uploaded_file.name.rsplit(".", 1)[-1].lower()

                    with get_connection() as conn:
                        conn.execute(
                            """
                            INSERT INTO lectures
                            (
                                title, university, department, stage,
                                subject, doctor, content, upload_date,
                                file_data, file_type
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                uploaded_file.name,
                                university,
                                department,
                                stage,
                                subject,
                                user["username"],
                                content,
                                datetime.now().isoformat(),
                                file_data,
                                file_type,
                            ),
                        )

                    st.success("تم رفع المحاضرة وحفظها بنجاح")
                    st.rerun()

                except Exception as error:
                    st.error(
                        f"حدث خطأ أثناء رفع المحاضرة: {error}"
                    )

            else:
                st.warning(
                    "يرجى اختيار الملف وإكمال المعلومات"
                )

        # حذف محاضرة
        st.divider()
        st.subheader("🗑️ حذف محاضرة")

        with get_connection() as conn:
            doctor_lectures = conn.execute(
                """
                SELECT id, title, subject
                FROM lectures
                WHERE doctor = ?
                """,
                (user["username"],),
            ).fetchall()

        if doctor_lectures:
            selected_lecture = st.selectbox(
                "اختر المحاضرة التي تريد حذفها",
                doctor_lectures,
                format_func=lambda row: f"{row[1]} - {row[2]}",
            )

            if st.button("حذف المحاضرة"):
                with get_connection() as conn:
                    conn.execute(
                        """
                        DELETE FROM lectures
                        WHERE id = ? AND doctor = ?
                        """,
                        (selected_lecture[0], user["username"]),
                    )

                st.success("تم حذف المحاضرة بنجاح")
                st.rerun()

        else:
            st.info("لا توجد محاضرات مرفوعة من حسابك")
