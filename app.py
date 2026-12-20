import streamlit as st
import json
import os
import re
import time
import random
from datetime import date, timedelta
from io import BytesIO

# Optional PDF reading libraries
try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    import requests
except ImportError:
    requests = None

# ==========================================
# Page Configuration & Beautiful Styling
# ==========================================
st.set_page_config(
    page_title="AI ExamGuru - Pocket & PC Practice",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    /* Clean Fonts & Smooth Colors */
    .stApp {
        font-family: 'Segoe UI', Roboto, 'Noto Sans Devanagari', sans-serif;
    }
    .hero-banner {
        background: linear-gradient(135deg, #1d4ed8 0%, #2563eb 55%, #3b82f6 100%);
        color: white;
        padding: 20px 24px;
        border-radius: 16px;
        margin-bottom: 18px;
        box-shadow: 0 6px 20px rgba(37, 99, 235, 0.22);
    }
    .hero-banner h1 {
        margin: 0;
        font-size: 1.7rem;
        font-weight: 800;
        color: white !important;
    }
    .hero-banner p {
        margin: 6px 0 0 0;
        opacity: 0.92;
        font-size: 0.95rem;
    }
    .stat-card {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-left: 5px solid #2563eb;
        border-radius: 12px;
        padding: 14px 16px;
        text-align: center;
        margin-bottom: 10px;
    }
    .stat-card.green { border-left-color: #059669; }
    .stat-card.amber { border-left-color: #d97706; }
    .stat-card.red { border-left-color: #dc2626; }
    .stat-card h2 {
        margin: 0;
        font-size: 1.6rem;
        color: #1e293b;
    }
    .stat-card span {
        font-size: 0.85rem;
        color: #64748b;
        font-weight: 600;
    }
    .q-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-left: 5px solid #2563eb;
        border-radius: 14px;
        padding: 16px 18px;
        margin-bottom: 14px;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
    }
    .kiran-box {
        background: #f0fdf4;
        border: 1px solid #bbf7d0;
        border-left: 4px solid #059669;
        border-radius: 10px;
        padding: 12px 14px;
        margin-top: 8px;
        color: #1e293b;
    }
    .rule-box {
        background: #fffbeb;
        border: 1px solid #fde68a;
        border-left: 4px solid #d97706;
        border-radius: 10px;
        padding: 10px 14px;
        margin-top: 8px;
        color: #1e293b;
    }
    .passage-box {
        background: #eff6ff;
        border: 1px solid #bfdbfe;
        border-left: 4px solid #2563eb;
        border-radius: 10px;
        padding: 12px 14px;
        margin-bottom: 10px;
        color: #1e293b;
    }
    /* Better button styling for Mobile & PC */
    .stButton > button {
        border-radius: 10px;
        font-weight: 600;
        min-height: 42px;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

DATA_FILE = "examguru_data.json"
SUBJECTS = {
    "english": "📘 English Grammar",
    "gs": "🌍 GS / GK",
    "reasoning": "🧠 Reasoning",
    "computer": "💻 Computer",
}

# ==========================================
# Data Load / Save & State Initialization
# ==========================================
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and "folders" in data and "questions" in data:
                    return data
        except Exception:
            pass
    return {
        "folders": [
            {"id": 1, "name": "Verb & Sentence Improvement", "subject": "english"}
        ],
        "questions": [],
        "goal": {"date": str(date.today()), "target": 30, "done": 0, "streak": 1},
    }

def save_data(data):
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

if "data" not in st.session_state:
    st.session_state.data = load_data()

if "api_key" not in st.session_state:
    st.session_state.api_key = ""

if "active_model" not in st.session_state:
    st.session_state.active_model = "gemini-2.5-flash"

if "test_state" not in st.session_state:
    st.session_state.test_state = {
        "active": False,
        "pool": [],
        "idx": 0,
        "answers": {},
        "start_time": 0,
        "submitted": False,
        "pos_mark": 2.0,
        "neg_mark": 0.5,
    }

data = st.session_state.data

# Reset daily goal if day changed
today_str = str(date.today())
if "goal" not in data:
    data["goal"] = {"date": today_str, "target": 30, "done": 0, "streak": 1}
elif data["goal"].get("date") != today_str:
    yesterday_str = str(date.today() - timedelta(days=1))
    streak = data["goal"].get("streak", 0) + 1 if (data["goal"].get("date") == yesterday_str and data["goal"].get("done", 0) > 0) else 0
    data["goal"] = {"date": today_str, "target": data["goal"].get("target", 30), "done": 0, "streak": streak}
    save_data(data)

def bump_goal(n=1):
    data["goal"]["done"] = data["goal"].get("done", 0) + n
    if data["goal"]["done"] > 0 and data["goal"].get("streak", 0) == 0:
        data["goal"]["streak"] = 1
    save_data(data)

# ==========================================
# Gemini API Helpers (Auto-Detect & Extraction)
# ==========================================
def detect_gemini_model(api_key):
    if not requests or not api_key:
        return "gemini-2.5-flash"
    try:
        r = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": api_key},
            timeout=15,
        )
        d = r.json()
        models = [
            m["name"].replace("models/", "")
            for m in d.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "flash" in m.get("name", "").lower()
        ]
        if models:
            # Prefer latest flash model
            models.sort(reverse=True)
            return models[0]
    except Exception:
        pass
    return "gemini-2.5-flash"

def call_gemini_json(api_key, prompt, temperature=0.1):
    candidates = list(dict.fromkeys([
        st.session_state.active_model,
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
    ]))
    last_err = None
    for model in candidates:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": temperature,
                },
            }
            r = requests.post(
                url,
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                json=payload,
                timeout=90,
            )
            res = r.json()
            if "error" in res:
                last_err = res["error"].get("message", "Unknown API error")
                continue
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            st.session_state.active_model = model
            clean = re.sub(r"```json|```", "", txt, flags=re.IGNORECASE).strip()
            s_idx = clean.find("[")
            e_idx = clean.rfind("]")
            if s_idx != -1 and e_idx > s_idx:
                return json.loads(clean[s_idx : e_idx + 1])
            return json.loads(clean)
        except Exception as e:
            last_err = str(e)
    raise RuntimeError(last_err or "Gemini API से जवाब नहीं मिला।")

# ==========================================
# PDF Reading (Multi-Column Aware)
# ==========================================
def extract_text_from_pdf(uploaded_file):
    raw_bytes = uploaded_file.read()
    pages_text = []

    if pdfplumber is not None:
        try:
            with pdfplumber.open(BytesIO(raw_bytes)) as pdf:
                for page in pdf.pages:
                    w = page.width
                    h = page.height
                    # Try reading as 2-column if both halves have text
                    left_box = (0, 0, w * 0.5, h)
                    right_box = (w * 0.5, 0, w, h)
                    left_txt = (page.crop(left_box).extract_text() or "").strip()
                    right_txt = (page.crop(right_box).extract_text() or "").strip()
                    if len(left_txt) > 120 and len(right_txt) > 120:
                        pages_text.append(left_txt + "\n" + right_txt)
                    else:
                        full_txt = (page.extract_text() or "").strip()
                        if full_txt:
                            pages_text.append(full_txt)
        except Exception:
            pages_text = []

    if not pages_text and PdfReader is not None:
        reader = PdfReader(BytesIO(raw_bytes))
        for page in reader.pages:
            t = (page.extract_text() or "").strip()
            if t:
                pages_text.append(t)

    return pages_text

def parse_chunk_with_gemini(api_key, chunk_text):
    prompt = f"""You are an expert Indian competitive exam (SSC, IBPS, Railways) PDF question extractor.
Extract EVERY multiple-choice question (MCQ) from the text below.
Handle ALL formats cleanly:
- Sentence Improvement with (1) ... (2) ... (3) ... (4) ... or 1. ... 2. ...
- Spotting Error with / or (A)/(B)/(C)/(D)/(E) or (1)/(2)/(3)/(4)
- Passage / Cloze Test (put shared passage in "passage" field if present)
- IGNORE answer keys (like "1. 3 2. 1 3. 3"), watermarks, headers, URLs, and teacher names.

Return ONLY a valid JSON array with this exact structure:
[
  {{
    "origNum": 1,
    "passage": "",
    "text": "Full clean question text without options",
    "options": [
      {{"label": "1", "text": "option 1 text"}},
      {{"label": "2", "text": "option 2 text"}},
      {{"label": "3", "text": "option 3 text"}},
      {{"label": "4", "text": "option 4 text"}}
    ]
  }}
]

TEXT:
{chunk_text}
"""
    return call_gemini_json(api_key, prompt, temperature=0.05)

def solve_questions_with_gemini(api_key, questions_batch, subject="english"):
    items_str = "\n".join([
        f"ID:{q['id']} | Q:{q['text']} | Options: " + " | ".join([f"({o['label']}) {o['text']}" for o in q.get("options", [])])
        for q in questions_batch
    ])
    prompt = f"""Solve these {subject} competitive exam MCQs in very clear, simple Hindi + English (Kiran book style 4-step explanation).
Return ONLY a valid JSON array:
[
  {{
    "id": 12345,
    "correct_option": "(1) ...",
    "meaning": "वाक्य/प्रश्न का आसान हिंदी संदर्भ",
    "error_part": "कहाँ गलती है या कौन सा हिस्सा बदलना है",
    "rule": "पीछे का मुख्य ग्रामर/विषय नियम (सरल भाषा में)",
    "correct_sentence": "सही वाक्य या अंतिम उत्तर"
  }}
]

QUESTIONS:
{items_str}
"""
    return call_gemini_json(api_key, prompt, temperature=0.1)

# ==========================================
# Sidebar: Settings, API Key & Backup
# ==========================================
with st.sidebar:
    st.markdown("### ⚙️ सेटिंग्स और API Key")
    api_in = st.text_input(
        "Gemini API Key (AIzaSy...)",
        value=st.session_state.api_key,
        type="password",
        placeholder="यहाँ API Key पेस्ट करें",
    )
    if api_in != st.session_state.api_key:
        st.session_state.api_key = api_in.strip()

    if st.button("🔍 Test API & Auto-Detect", use_container_width=True):
        if not st.session_state.api_key:
            st.error("पहले ऊपर Gemini API Key डालें।")
        else:
            with st.spinner("जाँच हो रही है..."):
                detected = detect_gemini_model(st.session_state.api_key)
                st.session_state.active_model = detected
                st.success(f"कनेक्शन तैयार! मॉडल: {detected}")

    st.divider()
    st.markdown("### 🎯 आज का डेली टास्क")
    new_target = st.number_input("रोज़ का लक्ष्य (सवाल):", min_value=5, max_value=500, value=int(data["goal"].get("target", 30)))
    if new_target != data["goal"].get("target"):
        data["goal"]["target"] = int(new_target)
        save_data(data)

    st.divider()
    st.markdown("### 💾 डेटा बैकअप (सेफ्टी)")
    backup_json = json.dumps(data, ensure_ascii=False, indent=2)
    st.download_button(
        label="⬇️ Download Backup (JSON)",
        data=backup_json,
        file_name=f"AI_ExamGuru_Backup_{today_str}.json",
        mime="application/json",
        use_container_width=True,
    )
    restore_file = st.file_uploader("⬆️ पुराना बैकअप रीस्टोर करें", type=["json"])
    if restore_file is not None:
        if st.button("डेटा मर्ज करें", use_container_width=True):
            try:
                inc = json.loads(restore_file.read().decode("utf-8"))
                inc_data = inc.get("data", inc)
                existing_f_ids = {f["id"] for f in data["folders"]}
                for f in inc_data.get("folders", []):
                    if f.get("id") not in existing_f_ids:
                        data["folders"].append(f)
                existing_texts = {q.get("text", "").strip().lower() for q in data["questions"]}
                added = 0
                for q in inc_data.get("questions", []):
                    t = q.get("text", "").strip().lower()
                    if t and t not in existing_texts:
                        data["questions"].append(q)
                        existing_texts.add(t)
                        added += 1
                save_data(data)
                st.success(f"✅ {added} नए सवाल सुरक्षित जुड़ गए!")
                st.rerun()
            except Exception as e:
                st.error(f"बैकअप फाइल में दिक्कत: {e}")

# ==========================================
# Main Header Banner
# ==========================================
st.markdown("""
<div class="hero-banner">
    <h1>📚 AI ExamGuru — स्मार्ट स्टडी ऐप</h1>
    <p>मोबाइल और पीसी दोनों के लिए • कोई भी PDF सीधे अपलोड करें • 4-स्टेप किरण-स्टाइल हल • CBT मॉक टेस्ट</p>
</div>
""", unsafe_allow_html=True)

# Top Navigation Tabs
tab_home, tab_upload, tab_study, tab_test = st.tabs([
    "🏠 डैशबोर्ड व फोल्डर्स",
    "📥 PDF अपलोड (AI)",
    "📖 नोट्स व 4-स्टेप हल",
    "📝 CBT मॉक टेस्ट",
])

# ==========================================
# TAB 1: HOME DASHBOARD & FOLDERS
# ==========================================
with tab_home:
    total_q = len(data["questions"])
    solved_q = sum(1 for q in data["questions"] if q.get("answer"))
    bm_q = sum(1 for q in data["questions"] if q.get("bookmarked"))
    wrong_q = sum(1 for q in data["questions"] if q.get("isWrong"))

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(f'<div class="stat-card"><h2>{total_q}</h2><span>कुल सवाल</span></div>', unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="stat-card green"><h2>{solved_q}</h2><span>AI हल तैयार</span></div>', unsafe_allow_html=True)
    with c3:
        st.markdown(f'<div class="stat-card amber"><h2>{bm_q}</h2><span>⭐ बुकमार्क</span></div>', unsafe_allow_html=True)
    with c4:
        st.markdown(f'<div class="stat-card red"><h2>{wrong_q}</h2><span>❌ गलत हुए</span></div>', unsafe_allow_html=True)

    goal_done = data["goal"].get("done", 0)
    goal_target = max(1, data["goal"].get("target", 30))
    st.markdown(f"**🎯 आज की प्रैक्टिस:** {goal_done} / {goal_target} सवाल • 🔥 स्ट्रीक: {data['goal'].get('streak', 1)} दिन")
    st.progress(min(1.0, goal_done / goal_target))

    st.divider()
    col_f1, col_f2 = st.columns([2, 1])
    with col_f1:
        st.subheader("आपके फोल्डर्स")
        if not data["folders"]:
            st.info("अभी कोई फोल्डर नहीं है। दाईं तरफ से नया फोल्डर बनाएं।")
        for f in data["folders"]:
            f_qs = [q for q in data["questions"] if q.get("folderId") == f["id"]]
            f_solved = sum(1 for q in f_qs if q.get("answer"))
            subj_label = SUBJECTS.get(f.get("subject", "english"), "📘 English")
            with st.container(border=True):
                fc1, fc2 = st.columns([3, 1])
                with fc1:
                    st.markdown(f"### 📁 {f['name']}")
                    st.caption(f"{subj_label} • कुल सवाल: **{len(f_qs)}** • हल तैयार: **{f_solved}**")
                with fc2:
                    if st.button("🗑️ हटाएं", key=f"del_f_{f['id']}", use_container_width=True):
                        data["folders"] = [x for x in data["folders"] if x["id"] != f["id"]]
                        data["questions"] = [q for q in data["questions"] if q.get("folderId") != f["id"]]
                        save_data(data)
                        st.rerun()
    with col_f2:
        st.subheader("➕ नया फोल्डर बनाएं")
        with st.container(border=True):
            fname = st.text_input("फोल्डर का नाम", placeholder="जैसे: Spotting Error, Cloze Test...")
            fsubj = st.selectbox("विषय चुनें", list(SUBJECTS.keys()), format_func=lambda k: SUBJECTS[k])
            if st.button("फोल्डर बनाएं", type="primary", use_container_width=True):
                if fname.strip():
                    data["folders"].append({"id": int(time.time() * 1000), "name": fname.strip(), "subject": fsubj})
                    save_data(data)
                    st.success(f"📁 '{fname.strip()}' बन गया!")
                    st.rerun()
                else:
                    st.warning("कृपया फोल्डर का नाम लिखें।")

# ==========================================
# TAB 2: PDF UPLOAD (ANY FORMAT -> GEMINI AI)
# ==========================================
with tab_upload:
    st.subheader("📥 कोई भी PDF अपलोड करें (AI स्मार्ट एक्सट्रैक्शन)")
    st.info("चाहे PDF 2-कॉलम हो, ब्रैकेट वाले `(1) ... (2) ...` विकल्प हों, या Spotting Error `/` वाले हों — Gemini AI उन्हें साफ-साफ अलग कर देगा।")

    if not data["folders"]:
        st.warning("पहले '🏠 डैशबोर्ड' में जाकर कम से कम एक फोल्डर बना लें।")
    else:
        target_folder_id = st.selectbox(
            "किस फोल्डर में सवाल जोड़ने हैं?",
            options=[f["id"] for f in data["folders"]],
            format_func=lambda fid: next((f["name"] for f in data["folders"] if f["id"] == fid), "General"),
        )
        uploaded_pdf = st.file_uploader("अपनी PDF फाइल चुनें", type=["pdf"])
        if uploaded_pdf is not None:
            if st.button("🚀 AI से PDF के सारे सवाल निकालें", type="primary", use_container_width=True):
                if not st.session_state.api_key:
                    st.error("⚠️ पहले बाईं तरफ (Sidebar) में अपनी Gemini API Key डालें।")
                else:
                    with st.spinner("PDF पढ़ी जा रही है..."):
                        pages = extract_text_from_pdf(uploaded_pdf)
                    if not pages:
                        st.error("इस PDF से टेक्स्ट नहीं निकल पाया। (अगर यह फोटो/स्कैन वाली PDF है, तो इसका टेक्स्ट कॉपी नहीं होता।)")
                    else:
                        progress_bar = st.progress(0)
                        status_txt = st.empty()
                        all_extracted = []
                        # Process 1-2 pages per chunk for high accuracy
                        chunks = ["\n\n".join(pages[i : i + 1]) for i in range(0, len(pages), 1)]
                        for idx, ch in enumerate(chunks):
                            status_txt.text(f"⏳ AI पेज {idx + 1} / {len(chunks)} पढ़ रहा है...")
                            try:
                                res = parse_chunk_with_gemini(st.session_state.api_key, ch)
                                if isinstance(res, list):
                                    all_extracted.extend(res)
                            except Exception as e:
                                st.warning(f"पेज {idx + 1} पर समस्या: {e}")
                            progress_bar.progress((idx + 1) / len(chunks))

                        existing_keys = {
                            re.sub(r"[^a-z0-9ऀ-ॿ]+", "", q.get("text", "").lower())
                            for q in data["questions"]
                            if q.get("folderId") == target_folder_id
                        }
                        added_cnt = 0
                        dup_cnt = 0
                        for i, item in enumerate(all_extracted):
                            q_text = str(item.get("text", "")).strip()
                            opts = item.get("options", [])
                            if len(q_text) < 5 or len(opts) < 2:
                                continue
                            norm = re.sub(r"[^a-z0-9ऀ-ॿ]+", "", q_text.lower())
                            if norm in existing_keys:
                                dup_cnt += 1
                                continue
                            existing_keys.add(norm)
                            data["questions"].append({
                                "id": int(time.time() * 1000) + i + random.randint(1, 9999),
                                "folderId": target_folder_id,
                                "origNum": item.get("origNum", i + 1),
                                "passage": item.get("passage", ""),
                                "text": q_text,
                                "options": opts,
                                "answer": None,
                                "explanation": None,
                                "bookmarked": False,
                                "isWrong": False,
                            })
                            added_cnt += 1
                        save_data(data)
                        status_txt.empty()
                        st.success(f"🎉 शानदार! **{added_cnt} नए सवाल** साफ-साफ जुड़ गए। ({dup_cnt} डुप्लीकेट छोड़े गए)")

# ==========================================
# TAB 3: STUDY MODE & 4-STEP KIRAN EXPLANATIONS
# ==========================================
with tab_study:
    st.subheader("📖 नोट्स और 4-स्टेप किरण-स्टाइल हल")
    folder_options = {"ALL": "📚 सभी सवाल", "REV": "📌 बुकमार्क व गलत सवाल"}
    for f in data["folders"]:
        folder_options[f["id"]] = f"📁 {f['name']}"

    sc1, sc2, sc3 = st.columns([2, 1, 1])
    with sc1:
        sel_study_f = st.selectbox("फोल्डर चुनें", list(folder_options.keys()), format_func=lambda k: folder_options[k])
    with sc2:
        filter_mode = st.selectbox("फ़िल्टर", ["सभी", "हल तैयार", "बिना हल", "⭐ बुकमार्क", "❌ गलत"])
    with sc3:
        search_txt = st.text_input("खोजें", placeholder="शब्द लिखें...")

    if sel_study_f == "ALL":
        study_qs = list(data["questions"])
    elif sel_study_f == "REV":
        study_qs = [q for q in data["questions"] if q.get("bookmarked") or q.get("isWrong")]
    else:
        study_qs = [q for q in data["questions"] if q.get("folderId") == sel_study_f]

    if filter_mode == "हल तैयार":
        study_qs = [q for q in study_qs if q.get("answer")]
    elif filter_mode == "बिना हल":
        study_qs = [q for q in study_qs if not q.get("answer")]
    elif filter_mode == "⭐ बुकमार्क":
        study_qs = [q for q in study_qs if q.get("bookmarked")]
    elif filter_mode == "❌ गलत":
        study_qs = [q for q in study_qs if q.get("isWrong")]

    if search_txt.strip():
        s_low = search_txt.strip().lower()
        study_qs = [q for q in study_qs if s_low in q.get("text", "").lower() or s_low in str(q.get("explanation", "")).lower()]

    unsolved_in_view = [q for q in study_qs if not q.get("answer")]
    if unsolved_in_view:
        if st.button(f"✨ AI से बचे हुए {len(unsolved_in_view)} सवालों के 4-स्टेप हल निकालें", type="primary"):
            if not st.session_state.api_key:
                st.error("पहले बाईं तरफ (Sidebar) में अपनी Gemini API Key डालें।")
            else:
                pb = st.progress(0)
                st_msg = st.empty()
                solved_now = 0
                batch_size = 5
                for i in range(0, len(unsolved_in_view), batch_size):
                    batch = unsolved_in_view[i : i + batch_size]
                    st_msg.text(f"⏳ हल हो रहे हैं ({i}/{len(unsolved_in_view)})...")
                    try:
                        res = solve_questions_with_gemini(st.session_state.api_key, batch)
                        for r in (res if isinstance(res, list) else []):
                            for q in data["questions"]:
                                if q["id"] == r.get("id"):
                                    q["answer"] = r.get("correct_option", "")
                                    q["explanation"] = {
                                        "meaning": r.get("meaning", ""),
                                        "error_part": r.get("error_part", ""),
                                        "rule": r.get("rule", ""),
                                        "correct_sentence": r.get("correct_sentence", ""),
                                    }
                                    solved_now += 1
                                    break
                        save_data(data)
                    except Exception as e:
                        st.warning(f"एक बैच में एरर: {e}")
                    pb.progress(min(1.0, (i + batch_size) / len(unsolved_in_view)))
                bump_goal(solved_now)
                st_msg.empty()
                st.success(f"✅ {solved_now} सवालों के 4-स्टेप हल सेव हो गए!")
                st.rerun()

    if not study_qs:
        st.info("इस फोल्डर/फ़िल्टर में अभी कोई सवाल नहीं है।")
    else:
        st.caption(f"कुल दिख रहे सवाल: **{len(study_qs)}**")
        for idx, q in enumerate(study_qs[:60]):
            with st.container(border=True):
                hc1, hc2, hc3 = st.columns([4, 1, 1])
                with hc1:
                    badge = "✅ हल तैयार" if q.get("answer") else "⏳ बिना हल"
                    st.markdown(f"**प्रश्न {idx + 1}** *(PDF #{q.get('origNum', '-')})* — `{badge}`")
                with hc2:
                    bm_label = "⭐" if q.get("bookmarked") else "☆"
                    if st.button(bm_label, key=f"bm_{q['id']}", help="बुकमार्क"):
                        q["bookmarked"] = not q.get("bookmarked", False)
                        save_data(data)
                        st.rerun()
                with hc3:
                    if st.button("🗑️", key=f"del_{q['id']}", help="सवाल हटाएं"):
                        data["questions"] = [x for x in data["questions"] if x["id"] != q["id"]]
                        save_data(data)
                        st.rerun()

                if q.get("passage"):
                    st.markdown(f'<div class="passage-box"><strong>📄 Passage:</strong> {q["passage"]}</div>', unsafe_allow_html=True)

                st.markdown(f"#### {q['text']}")
                for o in q.get("options", []):
                    st.markdown(f"- **({o.get('label', '')})** {o.get('text', '')}")

                if q.get("answer") or q.get("explanation"):
                    with st.expander("👁️ उत्तर और 4-स्टेप हल देखें"):
                        if q.get("answer"):
                            st.success(f"**सही उत्तर:** {q['answer']}")
                        exp = q.get("explanation") or {}
                        st.markdown(f"""
                        <div class="kiran-box">
                            <strong>1. संदर्भ:</strong> {exp.get("meaning", "-")}<br>
                            <strong>2. गलती/मुख्य बिंदु:</strong> {exp.get("error_part", "-")}
                        </div>
                        <div class="rule-box">
                            <strong>3. मुख्य नियम:</strong> {exp.get("rule", "-")}
                        </div>
                        <div class="kiran-box">
                            <strong>4. सही वाक्य/उत्तर:</strong> <b>{exp.get("correct_sentence", "-")}</b>
                        </div>
                        """, unsafe_allow_html=True)

# ==========================================
# TAB 4: SSC / IBPS STYLE CBT MOCK TEST
# ==========================================
with tab_test:
    ts = st.session_state.test_state
    if not ts["active"]:
        st.subheader("📝 SSC / IBPS CBT प्रैक्टिस टेस्ट")
        test_f_opts = {"ALL": "🎯 Mixed (सभी सवाल)", "REV": "📌 बुकमार्क व गलत सवाल"}
        for f in data["folders"]:
            test_f_opts[f["id"]] = f"📁 {f['name']}"

        tc1, tc2, tc3 = st.columns(3)
        with tc1:
            t_folder = st.selectbox("टेस्ट का फोल्डर", list(test_f_opts.keys()), format_func=lambda k: test_f_opts[k])
        with tc2:
            t_count = st.selectbox("सवालों की संख्या", [10, 20, 25, 50, "सभी"])
        with tc3:
            t_mark = st.selectbox("मार्किंग पैटर्न", ["SSC (+2 / -0.5)", "IBPS (+1 / -0.25)", "No Negative (+1 / 0)"])

        solved_only = st.checkbox("केवल वही सवाल लें जिनका AI हल तैयार है", value=False)

        if t_folder == "ALL":
            pool = list(data["questions"])
        elif t_folder == "REV":
            pool = [q for q in data["questions"] if q.get("bookmarked") or q.get("isWrong")]
        else:
            pool = [q for q in data["questions"] if q.get("folderId") == t_folder]

        if solved_only:
            pool = [q for q in pool if q.get("answer")]

        st.caption(f"इस सेट में उपलब्ध सवाल: **{len(pool)}**")
        if st.button("🚀 टेस्ट शुरू करें", type="primary", use_container_width=True, disabled=len(pool) == 0):
            random.shuffle(pool)
            if t_count != "सभी":
                pool = pool[: int(t_count)]
            pos_m, neg_m = (2.0, 0.5) if "SSC" in t_mark else (1.0, 0.25) if "IBPS" in t_mark else (1.0, 0.0)
            st.session_state.test_state = {
                "active": True,
                "pool": pool,
                "idx": 0,
                "answers": {},
                "start_time": time.time(),
                "submitted": False,
                "pos_mark": pos_m,
                "neg_mark": neg_m,
            }
            st.rerun()

    elif not ts["submitted"]:
        q = ts["pool"][ts["idx"]]
        total = len(ts["pool"])
        elapsed_sec = int(time.time() - ts["start_time"])
        mins, secs = divmod(elapsed_sec, 60)

        top1, top2, top3 = st.columns([2, 2, 1])
        with top1:
            st.markdown(f"### सवाल {ts['idx'] + 1} / {total}")
        with top2:
            st.markdown(f"**⏱️ समय:** `{mins:02d}:{secs:02d}`")
        with top3:
            if st.button("Exit ✕", use_container_width=True):
                ts["active"] = False
                st.rerun()

        st.progress((ts["idx"] + 1) / total)
        if q.get("passage"):
            st.markdown(f'<div class="passage-box"><strong>📄 Passage:</strong> {q["passage"]}</div>', unsafe_allow_html=True)

        st.markdown(f'<div class="q-card"><h4>{q["text"]}</h4></div>', unsafe_allow_html=True)

        opts = q.get("options", [])
        labels = [f"({o.get('label', '')}) {o.get('text', '')}" for o in opts]
        cur_pick = ts["answers"].get(str(q["id"]))
        default_idx = None
        for i, o in enumerate(opts):
            if str(o.get("label", "")) == str(cur_pick):
                default_idx = i
                break

        choice = st.radio("अपना उत्तर चुनें:", options=range(len(opts)), format_func=lambda i: labels[i], index=default_idx, key=f"radio_{q['id']}")
        if choice is not None:
            ts["answers"][str(q["id"])] = str(opts[choice].get("label", ""))

        nav1, nav2, nav3 = st.columns(3)
        with nav1:
            if st.button("← पिछला", disabled=ts["idx"] == 0, use_container_width=True):
                ts["idx"] -= 1
                st.rerun()
        with nav2:
            if ts["idx"] < total - 1:
                if st.button("Save & Next →", type="primary", use_container_width=True):
                    ts["idx"] += 1
                    st.rerun()
        with nav3:
            if st.button("✅ Submit Test", type="primary" if ts["idx"] == total - 1 else "secondary", use_container_width=True):
                ts["submitted"] = True
                bump_goal(len(ts["answers"]))
                st.rerun()

    else:
        st.subheader("📊 टेस्ट परिणाम")
        ok = 0
        bad = 0
        unans = 0
        pos_m = ts["pos_mark"]
        neg_m = ts["neg_mark"]

        for q in ts["pool"]:
            picked = str(ts["answers"].get(str(q["id"]), "")).strip().upper()
            raw_ans = str(q.get("answer") or "")
            m = re.search(r"\(?([1-5A-Ea-e])\)?", raw_ans)
            right = m.group(1).upper() if m else ""
            if not picked:
                unans += 1
            elif right and picked == right:
                ok += 1
                q["isWrong"] = False
            elif right and picked != right:
                bad += 1
                q["isWrong"] = True
        save_data(data)

        net = ok * pos_m - bad * neg_m
        acc = round((ok / (ok + bad)) * 100) if (ok + bad) > 0 else 0

        rc1, rc2, rc3, rc4 = st.columns(4)
        with rc1:
            st.markdown(f'<div class="stat-card"><h2>{net:.2f}</h2><span>नेट स्कोर</span></div>', unsafe_allow_html=True)
        with rc2:
            st.markdown(f'<div class="stat-card green"><h2>{ok}</h2><span>सही उत्तर</span></div>', unsafe_allow_html=True)
        with rc3:
            st.markdown(f'<div class="stat-card red"><h2>{bad}</h2><span>गलत उत्तर</span></div>', unsafe_allow_html=True)
        with rc4:
            st.markdown(f'<div class="stat-card amber"><h2>{acc}%</h2><span>Accuracy</span></div>', unsafe_allow_html=True)

        if st.button("🔄 नया टेस्ट शुरू करें", type="primary"):
            ts["active"] = False
            st.rerun()

        st.divider()
        for idx, q in enumerate(ts["pool"]):
            picked = ts["answers"].get(str(q["id"]), "—")
            with st.container(border=True):
                st.markdown(f"**प्रश्न {idx + 1}:** {q['text']}")
                st.markdown(f"आपका जवाब: **{picked}** | सही उत्तर: **{q.get('answer') or 'अभी हल नहीं है'}**")
                if q.get("explanation") and q["explanation"].get("rule"):
                    st.caption(f"💡 नियम: {q['explanation']['rule']}")
