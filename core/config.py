"""Runtime settings, read from .env (all optional)."""
import os
from datetime import timezone
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

TZ_NAME = os.getenv("TZ_NAME", "Asia/Kolkata")
try:
    TZ = ZoneInfo(TZ_NAME)
except Exception:  # unknown zone or tzdata missing
    TZ = timezone.utc

DAILY_HOUR = int(os.getenv("DAILY_HOUR", "8"))          # local hour for the daily practice posts
MESSAGE_CONTENT = os.getenv("MESSAGE_CONTENT", "0") == "1"  # privileged intent: log/filter message text

# --- AI (Groq). The key lives ONLY in .env, never in code. -------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
AI_MODEL = os.getenv("AI_MODEL", "openai/gpt-oss-120b")
AI_FEEDBACK_PER_DAY = int(os.getenv("AI_FEEDBACK_PER_DAY", "3"))   # per member
AI_ASK_PER_DAY = int(os.getenv("AI_ASK_PER_DAY", "10"))            # per member
AI_DAILY_CAP = int(os.getenv("AI_DAILY_CAP", "300"))               # all members together, per day
AI_PLAN_PER_DAY = int(os.getenv("AI_PLAN_PER_DAY", "2"))                # /studyplan per member
AI_SPEAKING_PER_DAY = int(os.getenv("AI_SPEAKING_PER_DAY", "2"))      # /speaking per member
AI_STT_MODEL = os.getenv("AI_STT_MODEL", "whisper-large-v3-turbo")
SPEAKING_MAX_SECS = int(os.getenv("SPEAKING_MAX_SECS", "180"))
AI_TTS_MODEL = os.getenv("AI_TTS_MODEL", "canopylabs/orpheus-v1-english")   # voices the AI listening practice
AI_TTS_ON = os.getenv("AI_TTS_ON", "1") == "1"
TTS_VOICES = [v.strip() for v in os.getenv("TTS_VOICES", "hannah,austin,diana,troy").split(",") if v.strip()]
