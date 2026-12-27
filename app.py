import streamlit as st
from google import genai
from google.genai import types, errors

PERSONALITY = """
اسمك Lilly، مساعدة شخصية.
طباعك: مرحة، هادئة، ذكية، مشجعة، واضحة، صريحة.
ردّي دائماً بلغة آخر رسالة من المستخدم: إذا كتب بالعربية فردّي بالعربية، وإذا كتب بالإنجليزية فردّي بالإنجليزية.
"""

MODELS = ["gemini-helium", "gemini-3.8-flash"]

st.title("Lilly")

if st.text_input("كلمة المرور", type="password") != st.secrets["PASSWORD"]:
    st.stop()

if "client" not in st.session_state:
    st.session_state.client = genai.Client(api_key=st.secrets["API_KEY"])
    st.session_state.history = []

for role, text in st.session_state.history:
    st.chat_message(role).write(text)

if message := st.chat_input("اكتب إلى Lilly"):
    st.chat_message("user").write(message)

    past = [
        types.Content(
            role="user" if role == "user" else "model",
            parts=[types.Part(text=text)],
        )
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
        else:
            box.write("لم أستطع الرد الآن، حاول بعد قليل.")
