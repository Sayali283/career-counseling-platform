import json
import logging
import os

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .models import ChatMessage

logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = 2000
MAX_HISTORY_MESSAGES = 20
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

CAREER_FILE = os.path.join(settings.BASE_DIR, "chatbot", "careers.json")
try:
    with open(CAREER_FILE, encoding="utf-8") as f:
        career_data = json.load(f)
except Exception as exc:
    logger.warning("Could not load careers.json from %s: %s", CAREER_FILE, exc)
    career_data = {}


def _generate_gemini_reply(prompt: str) -> str | None:
    """Call Gemini via google-genai SDK. Returns None when API key is not configured."""
    api_key = (os.getenv("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        return None

    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=20000),
    )
    model_name = (os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    response = client.models.generate_content(model=model_name, contents=prompt)
    return (getattr(response, "text", "") or "").strip()


def _match_career_context(user_message: str) -> tuple[str, str]:
    lowered = user_message.lower()
    for key, info in career_data.items():
        if key in lowered:
            return key, info
    return "", ""


@login_required
def chatbot_page(request):
    return render(request, "chatbot/chatbot_page.html")


@login_required
def get_messages(request):
    """Return previous chat messages for the logged-in user."""
    messages_qs = ChatMessage.objects.filter(user=request.user).order_by("timestamp")
    data = [{"sender": m.sender, "text": m.message} for m in messages_qs]
    return JsonResponse({"messages": data})


@login_required
@require_POST
def new_chat(request):
    """Clear all previous messages for the current user."""
    ChatMessage.objects.filter(user=request.user).delete()
    return JsonResponse({"status": "ok"})


@login_required
@require_POST
def chat(request):
    """Handle a new user message, generate bot reply, and store both."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"error": "Invalid payload format."}, status=400)

    user_message = (data.get("message") or "").strip()
    if not user_message:
        return JsonResponse({"reply": "Please enter a message."})
    if len(user_message) > MAX_MESSAGE_LENGTH:
        return JsonResponse(
            {"error": f"Message must be {MAX_MESSAGE_LENGTH} characters or fewer."},
            status=400,
        )

    ChatMessage.objects.create(user=request.user, sender="user", message=user_message)

    matched_key, context = _match_career_context(user_message)

    recent_history = list(
        ChatMessage.objects.filter(user=request.user).order_by("-timestamp")[:MAX_HISTORY_MESSAGES]
    )
    recent_history.reverse()
    history_text = "\n".join(f"{m.sender.capitalize()}: {m.message}" for m in recent_history)

    prompt = (
        "You are a helpful career counseling assistant.\n"
        "Here is the recent conversation:\n"
        f"{history_text}\n\n"
        f"Additional domain context (if relevant): {context}\n\n"
        "Provide a clear, accurate, student-friendly response."
    )

    if not (os.getenv("GOOGLE_API_KEY") or "").strip():
        if context:
            bot_reply = (
                f"Here is an overview of {matched_key.title()}: {context} "
                "(Live AI responses require GOOGLE_API_KEY to be configured.)"
            )
            ChatMessage.objects.create(user=request.user, sender="bot", message=bot_reply)
            return JsonResponse({"reply": bot_reply, "fallback": True})
        return JsonResponse(
            {"error": "Chatbot AI service is not configured (missing GOOGLE_API_KEY)."},
            status=503,
        )

    try:
        bot_reply = _generate_gemini_reply(prompt)
        if not bot_reply:
            raise ValueError("Empty response from Gemini model")
    except Exception as exc:
        logger.warning("Gemini chat generation failed: %s", exc)
        if context:
            bot_reply = (
                f"Live AI is temporarily unavailable, but here is an overview of "
                f"{matched_key.title()}: {context}"
            )
            ChatMessage.objects.create(user=request.user, sender="bot", message=bot_reply)
            return JsonResponse({"reply": bot_reply, "fallback": True})
        return JsonResponse(
            {"error": "Unable to generate a response right now. Please try again later."},
            status=502,
        )

    ChatMessage.objects.create(user=request.user, sender="bot", message=bot_reply)
    return JsonResponse({"reply": bot_reply})
