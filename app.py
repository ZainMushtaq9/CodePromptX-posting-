import os
import streamlit as st
import sqlalchemy as sa
from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.orm import sessionmaker, declarative_base
from cryptography.fernet import Fernet
from datetime import datetime
from dotenv import load_dotenv
import requests
import json

# -------------------------------
# 🔧 Load environment variables
# -------------------------------
load_dotenv()
DB_URL = os.getenv("DB_URL")
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
IS_CLOUD = os.getenv("STREAMLIT_CLOUD", "true").lower() == "true"

# -------------------------------
# 🔐 Encryption utilities
# -------------------------------
fernet = Fernet(ENCRYPTION_KEY.encode())

def encrypt_text(text: str) -> str:
    return fernet.encrypt(text.encode()).decode()

def decrypt_text(token: str) -> str:
    return fernet.decrypt(token.encode()).decode()

# -------------------------------
# 🧱 Database setup
# -------------------------------
engine = sa.create_engine(DB_URL, echo=False)
Base = declarative_base()

class Credential(Base):
    __tablename__ = "credentials"
    id = Column(Integer, primary_key=True)
    platform = Column(String(50))
    encrypted_key = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class PostPlan(Base):
    __tablename__ = "postplans"
    id = Column(Integer, primary_key=True)
    platform = Column(String(50))
    caption = Column(Text)
    hashtags = Column(Text)
    cta = Column(Text)
    schedule = Column(String(50))
    video_path = Column(String(200))
    status = Column(String(50), default="draft")
    created_at = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine)

# -------------------------------
# 🧩 LangGraph-style orchestration
# -------------------------------

def content_prep(base_caption, hashtags, cta):
    """Prepare combined base input for AI."""
    return f"{base_caption}\n\n{' '.join(hashtags)}\n\n{cta}"

def platform_variant(prepped, platform):
    """Call Groq for platform-optimized variant."""
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    data = {
        "model": "groq/compound-mini",
        "messages": [
            {"role": "system", "content": f"Optimize for {platform} short-form content"},
            {"role": "user", "content": prepped}
        ]
    }
    try:
        res = requests.post("https://api.groq.com/v1/chat/completions", headers=headers, json=data)
        return res.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"[Error generating variant: {e}]"

def compliance_check(variant):
    """Basic compliance and content sanity check."""
    if any(w in variant.lower() for w in ["hate", "violence", "illegal"]):
        return "❌ Rejected for sensitive content."
    return "✅ Compliant and ready."

def post_plan(variant, platform):
    """Return structured plan preview."""
    return {
        "platform": platform,
        "variant": variant,
        "status": "Ready for manual posting"
    }

# -------------------------------
# 🚀 Streamlit App UI
# -------------------------------
st.set_page_config(page_title="CodePromptX AI Composer", layout="wide")
st.title("⚙️ CodePromptX — AI Content Composer")

tab1, tab2 = st.tabs(["Settings", "Composer"])

# -------------------------------
# 🧠 SETTINGS TAB
# -------------------------------
with tab1:
    st.header("🔐 Platform Credentials")
    session = Session()

    platform = st.selectbox("Select Platform", ["TikTok", "Instagram", "YouTube", "Facebook", "Threads"])
    key_input = st.text_input("Access Token / API Key", type="password")

    col1, col2, col3 = st.columns(3)
    if col1.button("💾 Save"):
        enc = encrypt_text(key_input)
        session.add(Credential(platform=platform, encrypted_key=enc))
        session.commit()
        st.success("Saved encrypted credential.")
    if col2.button("🧪 Test"):
        st.info("Test simulated — connection OK (for demo).")
    if col3.button("🧹 Purge All"):
        session.query(Credential).delete()
        session.commit()
        st.warning("All credentials removed.")

# -------------------------------
# 🎬 COMPOSER TAB
# -------------------------------
with tab2:
    st.header("🎨 Content Composer & AI Variant Generator")

    video = st.file_uploader("Upload MP4 Video", type=["mp4"])
    base_caption = st.text_area("Base Caption")
    hashtags = st.text_input("Hashtags (comma separated)").split(",")
    cta = st.text_input("Call to Action")
    schedule = st.text_input("Schedule Time (optional)")

    platform_choice = st.selectbox("Target Platform", ["TikTok", "Instagram", "YouTube", "Facebook", "Threads"])

    if st.button("⚡ Generate Variant"):
        prepped = content_prep(base_caption, hashtags, cta)
        variant = platform_variant(prepped, platform_choice)
        check = compliance_check(variant)
        plan = post_plan(variant, platform_choice)

        st.subheader("🧠 Generated Variant")
        st.code(variant, language="markdown")
        st.subheader("✅ Compliance Status")
        st.write(check)

        if "✅" in check:
            if st.button("💾 Save Post Plan"):
                new_plan = PostPlan(
                    platform=platform_choice,
                    caption=variant,
                    hashtags=",".join(hashtags),
                    cta=cta,
                    schedule=schedule,
                    video_path=video.name if video else "N/A"
                )
                session.add(new_plan)
                session.commit()
                st.success("Post plan saved locally.")
        else:
            st.warning("Post not compliant — please revise content manually.")

if IS_CLOUD:
    st.info("🌐 Running in Streamlit Cloud mode — API posting only, no Selenium.")
else:
    st.info("💻 Local mode enabled — ready for manual or script-based posting.")
