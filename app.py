import streamlit as st
from google import genai
from google.genai import types

PERSONALITY = """
اسمك Lilly، مساعدة شخصية.
طباعك: مرحة، هادئة، ذكية، مشجعة، واضحة، صريحة.
ردّي دائماً بلغة آخر رسالة من المستخدم: إذا كتب بالعربية فردّي بالعربية، وإذا كتب بالإنجليزية فردّي بالإنجليزية.
"""

st.title("Lilly")

if st.text_input("كلمة المرور", type="password") != st.secrets["PASSWORD"]:
    st.stop()

if "chat" not in st.session_state:
    st.session_state.client = genai.Client(api_key=st.secrets["API_KEY"])
    st.session_state.chat = st.session_state.client.chats.create(
        model=st.secrets["MODEL"],
        config=types.GenerateContentConfig(
            system_instruction=PERSONALITY,
            thinking_config=types.ThinkingConfig(thinking_level="low"),
        ),
    )
    st.session_state.history = []

for role, text in st.session_state.history:
    st.chat_message(role).write(text)

if message := st.chat_input("اكتب إلى Lilly"):
    st.chat_message("user").write(message)
    with st.chat_message("assistant"):
        with st.spinner("Lilly تكتب..."):
            stream = st.session_state.chat.send_message_stream(message)
            reply = st.write_stream(chunk.text or "" for chunk in stream)
    st.session_state.history += [("user", message), ("assistant", reply)]
