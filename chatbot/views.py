import json
import logging
import os

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from career_counseling.ratelimit import is_rate_limited

from .models import ChatMessage, ChatSession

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


def _attach_legacy_messages(user, session: ChatSession):
    ChatMessage.objects.filter(user=user, session__isnull=True).update(session=session)


def _get_or_create_active_session(user, session_id=None) -> ChatSession:
    if session_id is not None:
        return get_object_or_404(ChatSession, id=session_id, user=user)
    session = ChatSession.objects.filter(user=user).order_by("-updated_at").first()
    if session is None:
        session = ChatSession.objects.create(user=user, title="Career Chat")
    _attach_legacy_messages(user, session)
    return session


@login_required
def chatbot_page(request):
    return render(request, "chatbot/chatbot_page.html")


@login_required
def get_sessions(request):
    sessions = ChatSession.objects.filter(user=request.user).order_by("-updated_at")
    data = [
        {"id": s.id, "title": s.title, "updated_at": s.updated_at.isoformat()}
        for s in sessions
    ]
    return JsonResponse({"sessions": data})


@login_required
def get_messages(request):
    """Return messages for a selected session (or latest session for the logged-in user)."""
    raw_sid = request.GET.get("session_id")
    session_id = None
    if raw_sid:
        try:
            session_id = int(raw_sid)
        except ValueError:
            return JsonResponse({"error": "Invalid session_id"}, status=400)

    if session_id is not None:
        session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    else:
        session = ChatSession.objects.filter(user=request.user).order_by("-updated_at").first()
        if session is None:
            legacy_qs = ChatMessage.objects.filter(user=request.user, session__isnull=True)
            if not legacy_qs.exists():
                return JsonResponse({"session_id": None, "messages": []})
            session = ChatSession.objects.create(user=request.user, title="Career Chat")
            _attach_legacy_messages(request.user, session)

    messages_qs = ChatMessage.objects.filter(user=request.user, session=session).order_by(
        "timestamp"
    )
    data = [{"sender": m.sender, "text": m.message} for m in messages_qs]
    return JsonResponse({"session_id": session.id, "title": session.title, "messages": data})


@login_required
@require_POST
def new_chat(request):
    """Create a fresh chat session while preserving previous conversation history."""
    session = ChatSession.objects.create(user=request.user, title="New Chat")
    return JsonResponse(
        {
            "status": "ok",
            "session": {
                "id": session.id,
                "title": session.title,
                "updated_at": session.updated_at.isoformat(),
            },
        }
    )


@login_required
@require_POST
def delete_session(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    session.delete()
    return JsonResponse({"status": "deleted"})


@login_required
@require_POST
def chat(request):
    """Handle a new user message, generate bot reply, and store both in the active session."""
    if is_rate_limited("chatbot", str(request.user.id), limit=20, window_seconds=300):
        return JsonResponse(
            {"error": "Chat rate limit reached. Please wait a few minutes before sending more messages."},
            status=429,
        )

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

    raw_sid = data.get("session_id")
    session_id = None
    if raw_sid is not None and raw_sid != "":
        try:
            session_id = int(raw_sid)
        except (TypeError, ValueError):
            return JsonResponse({"error": "Invalid session_id."}, status=400)

    session = _get_or_create_active_session(request.user, session_id=session_id)
    if session.title in ("New Chat", "Career Chat") and not session.messages.exists():
        session.title = user_message[:60]
    session.save()

    ChatMessage.objects.create(
        user=request.user, session=session, sender="user", message=user_message
    )

    matched_key, context = _match_career_context(user_message)

    recent_history = list(
        ChatMessage.objects.filter(user=request.user, session=session).order_by("-timestamp")[
            :MAX_HISTORY_MESSAGES
        ]
    )
    recent_history.reverse()
    history_text = "\n".join(f"{m.sender.capitalize()}: {m.message}" for m in recent_history)

    prompt = (
        "You are a helpful career counseling assistant.\n"
        "Here is the recent conversation:\n"
        f"{history_text}\n\n"
        f"Additional domain context (if relevant): {context}\n\n"
        "Provide a clear, accurate, student-friendly response using clean markdown where helpful."
    )

    if not (os.getenv("GOOGLE_API_KEY") or "").strip():
        if context:
            bot_reply = (
                f"Here is an overview of **{matched_key.title()}**: {context}\n\n"
                "*(Live AI responses require `GOOGLE_API_KEY` to be configured.)*"
            )
            ChatMessage.objects.create(
                user=request.user, session=session, sender="bot", message=bot_reply
            )
            return JsonResponse(
                {
                    "reply": bot_reply,
                    "fallback": True,
                    "session_id": session.id,
                    "session_title": session.title,
                }
            )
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
                f"**{matched_key.title()}**: {context}"
            )
            ChatMessage.objects.create(
                user=request.user, session=session, sender="bot", message=bot_reply
            )
            return JsonResponse(
                {
                    "reply": bot_reply,
                    "fallback": True,
                    "session_id": session.id,
                    "session_title": session.title,
                }
            )
        return JsonResponse(
            {"error": "Unable to generate a response right now. Please try again later."},
            status=502,
        )

    ChatMessage.objects.create(
        user=request.user, session=session, sender="bot", message=bot_reply
    )
    return JsonResponse(
        {
            "reply": bot_reply,
            "session_id": session.id,
            "session_title": session.title,
        }
    )
