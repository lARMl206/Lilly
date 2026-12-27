import base64, json, re, requests
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
from google import genai
from google.genai import types, errors

PERSONALITY = """
اسمك Lilly، مساعدة شخصية.
طباعك: مرحة، هادئة، ذكية، مشجعة، واضحة، صريحة.
ردّي دائماً بلغة آخر رسالة من المستخدم: إذا كتب بالعربية فردّي بالعربية، وإذا كتب بالإنجليزية فردّي بالإنجليزية.
اجعلي ردودك مختصرة، إلا إذا طلب المستخدم التفصيل.
"""
MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-helium"]

st.title("Lilly")
st.markdown("""
<style>
[data-testid="stChatMessage"] {border-radius: 18px; padding: 14px;}
[data-testid="stChatMessage"] p {unicode-bidi: plaintext; text-align: start;}
h1 {text-align: center; color: #b388ff;}
</style>
""", unsafe_allow_html=True)

if st.text_input("كلمة المرور", type="password") != st.secrets["PASSWORD"]:
    st.stop()

URL = f"https://api.github.com/repos/{st.secrets['GH_REPO']}/contents/chats"
HEAD = {"Authorization": f"Bearer {st.secrets['GH_TOKEN']}"}

def get(path=""):
    r = requests.get(URL + path, headers=HEAD, timeout=20)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()

def save(name, history):
    old = get("/" + name)
    text = json.dumps(history, ensure_ascii=False)
    data = {"message": "save chat", "content": base64.b64encode(text.encode()).decode()}
    if old:
        data["sha"] = old["sha"]
    requests.put(f"{URL}/{name}", headers=HEAD, json=data, timeout=20).raise_for_status()

def make_name(first_message):
    now = datetime.now(ZoneInfo("Asia/Riyadh")).strftime("%Y-%m-%d_%H-%M-%S")
    words = re.sub(r"[^\w\s-]", "", first_message).split()
    title = " ".join(words[:5])[:40] or "محادثة"
    return f"{now}__{title}.json"

def label(name):
    if "__" in name:
        return name[:-5].split("__", 1)[1] + " · " + name[5:10]
    return name[:16].replace("_", " ")

def new_chat():
    st.session_state.chat_id = None
    st.session_state.history = []
    st.session_state.pick = None

def open_chat():
    name = st.session_state.pick
    if name:
        file = get("/" + name)
        st.session_state.history = json.loads(base64.b64decode(file["content"]))
        st.session_state.chat_id = name

def delete_chat():
    name = st.session_state.chat_id
    old = get("/" + name)
    if old:
        data = {"message": "delete chat", "sha": old["sha"]}
        requests.delete(f"{URL}/{name}", headers=HEAD, json=data, timeout=20).raise_for_status()
    new_chat()

if "client" not in st.session_state:
    st.session_state.client = genai.Client(
        api_key=st.secrets["API_KEY"],
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )
    new_chat()

with st.sidebar:
    st.button("محادثة جديدة", on_click=new_chat)
    names = sorted([f["name"] for f in get() or []], reverse=True)
    st.selectbox("المحادثات السابقة", names, index=None, key="pick",
                 on_change=open_chat, format_func=label)
    if st.session_state.chat_id:
        with st.popover("🗑️ حذف المحادثة الحالية"):
            st.write("هل أنت متأكد؟")
            st.button("نعم، احذفها", on_click=delete_chat)

for role, text in st.session_state.history:
    st.chat_message(role).write(text)

if message := st.chat_input("اكتب إلى Lilly"):
    st.chat_message("user").write(message)
    past = [
        types.Content(role="user" if role == "user" else "model",
                      parts=[types.Part(text=text)])
        for role, text in st.session_state.history
    ]
    with st.chat_message("assistant"):
        box = st.empty()
        reply = ""
        for model in MODELS:
            try:
                box.write("Lilly تكتب...")
                chat = st.session_state.client.chats.create(
                    model=model,
                    history=past,
                    config=types.GenerateContentConfig(
                        system_instruction=PERSONALITY,
                        thinking_config=types.ThinkingConfig(thinking_level="low"),
                    ),
                )
                reply = ""
                for chunk in chat.send_message_stream(message):
                    reply += chunk.text or ""
                    box.write(reply)
                st.caption(model)
                break
            except errors.APIError as e:
                if e.code not in (429, 500, 503, 504):
                    raise
                reply = ""

        if reply:
            st.session_state.history += [("user", message), ("assistant", reply)]
            is_new = st.session_state.chat_id is None
            name = st.session_state.chat_id or make_name(message)
            try:
                save(name, st.session_state.history)
                st.session_state.chat_id = name
                if is_new:
                    st.rerun()
            except requests.RequestException:
                st.warning("لم تُحفظ المحادثة، تأكد من GH_TOKEN و GH_REPO.")
        else:
            box.write("لم أستطع الرد الآن، حاول بعد قليل.")
