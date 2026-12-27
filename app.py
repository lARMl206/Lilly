import base64, json, re, time, requests
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
from google import genai
from google.genai import types, errors

PERSONALITY = """
اسمك Lilly، مساعدة شخصية.
طباعك: مرحة، هادئة، ذكية، مشجعة، واضحة، صريحة.
ردّي دائماً بلغة آخر رسالة من المستخدم: إذا كتب بالعربية فردّي بالعربية، وإذا كتب بالإنجليزية فردّي بالإنجليزية.
عند الرد بالعربية استخدمي العربية الفصحى دائماً، حتى لو كتب المستخدم بالعامية.
اكتبي بعربية سليمة وواضحة، ولا تخلطي حروفاً إنجليزية داخل الكلمات العربية.
اجعلي ردودك مختصرة، إلا إذا طلب المستخدم التفصيل.
"""
MEMORY_RULE = """
فيما يلي رسائل قديمة من المستخدم. هي ذاكرة صامتة:
لا تذكري شيئاً منها من تلقاء نفسك. استخدميها فقط إذا سألك عنها، أو طلب منك ذلك،
أو كانت ضرورية لفهم كلامه الحالي. التحية تُرد بتحية بسيطة دون ذكر اهتماماته.
لا تقولي إنك ترجعين إلى ذاكرة أو رسائل سابقة، وتحدثي بشكل طبيعي. الأحدث هو المعتمد.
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

API = f"https://api.github.com/repos/{st.secrets['GH_REPO']}/contents/"
HEAD = {"Authorization": f"Bearer {st.secrets['GH_TOKEN']}"}

def get(path):
    r = requests.get(API + path, headers=HEAD, timeout=20)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()

def load(path, default):
    f = get(path)
    return json.loads(base64.b64decode(f["content"])) if f else default

def save(path, obj):
    old = get(path)
    text = json.dumps(obj, ensure_ascii=False)
    data = {"message": "save", "content": base64.b64encode(text.encode()).decode()}
    if old:
        data["sha"] = old["sha"]
    requests.put(API + path, headers=HEAD, json=data, timeout=20).raise_for_status()

def remove(path):
    for attempt in range(5):
        old = get(path)
        if not old:
            return
        data = {"message": "delete", "sha": old["sha"]}
        r = requests.delete(API + path, headers=HEAD, json=data, timeout=20)
        if r.ok or r.status_code == 404:
            return
        time.sleep(attempt + 1)
    r.raise_for_status()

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
        st.session_state.history = load("chats/" + name, [])
        st.session_state.chat_id = name

def select_all(names):
    st.session_state.to_delete = names

def delete_selected():
    selected = st.session_state.to_delete
    for name in selected:
        remove("chats/" + name)
    if st.session_state.chat_id in selected:
        new_chat()
    st.session_state.pick = None
    st.session_state.to_delete = []
    st.session_state.sure = False

def clear_memory():
    remove("memory.json")

if "client" not in st.session_state:
    st.session_state.client = genai.Client(
        api_key=st.secrets["API_KEY"],
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )
    new_chat()

with st.sidebar:
    choice = st.selectbox("النموذج", ["تلقائي"] + MODELS)
    st.button("محادثة جديدة", on_click=new_chat)
    names = sorted([f["name"] for f in get("chats") or []], reverse=True)
    st.selectbox("المحادثات السابقة", names, index=None, key="pick",
                 on_change=open_chat, format_func=label)
    with st.popover("🗑️ حذف محادثات"):
        st.button("تحديد الكل", on_click=select_all, args=(names,))
        selected = st.multiselect("اختر المحادثات", names,
                                  key="to_delete", format_func=label)
        sure = st.checkbox("أنا متأكد من الحذف", key="sure")
        st.button("احذف المحدد", on_click=delete_selected,
                  disabled=not (selected and sure))
    with st.popover("🧠 مسح الذاكرة"):
        st.write("ستنسى Lilly ما أخبرتها به سابقاً.")
        st.button("نعم، امسحها", on_click=clear_memory)

for role, text in st.session_state.history:
    st.chat_message(role).write(text)

if message := st.chat_input("اكتب إلى Lilly"):
    st.chat_message("user").write(message)
    past = [
        types.Content(role="user" if role == "user" else "model",
                      parts=[types.Part(text=text)])
        for role, text in st.session_state.history
    ]
    memory = load("memory.json", [])
    system = PERSONALITY
    if memory:
        system += MEMORY_RULE + "\n".join("- " + m for m in memory)

    lang = "العربية الفصحى" if re.search("[\u0600-\u06FF]", message) else "English"
    system += f"\nلغة هذا الرد يجب أن تكون: {lang}. هذه القاعدة أهم من لغة الرسائل السابقة."

    with st.chat_message("assistant"):
        box = st.empty()
        reply = ""
        for model in (MODELS if choice == "تلقائي" else [choice]):
            try:
                box.write("Lilly تكتب...")
                chat = st.session_state.client.chats.create(
                    model=model,
                    history=past,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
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
                save("chats/" + name, st.session_state.history)
                st.session_state.chat_id = name
                save("memory.json", (memory + [message[:300]])[-200:])
                if is_new:
                    st.rerun()
            except requests.RequestException:
                st.warning("لم تُحفظ المحادثة، تأكد من GH_TOKEN و GH_REPO.")
        else:
            box.write("لم أستطع الرد الآن، حاول بعد قليل.")
