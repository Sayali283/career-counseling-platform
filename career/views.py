import json
import logging
import mimetypes
import os
import random
import re
from collections import Counter

try:
    import joblib
except ImportError:
    joblib = None

try:
    import numpy as np
except ImportError:
    np = None
import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Case, Prefetch, Q, When
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template import TemplateDoesNotExist
from django.template.loader import get_template
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from career_counseling.ratelimit import get_client_ip, is_rate_limited

from .forms import CustomUserCreationForm, LoginForm, ProfileForm
from .storage import normalize_media_name
from .models import (
    Course,
    Domain,
    DomainQuestion,
    DomainTestResult,
    InterestOption,
    InterestQuestion,
    InterestResult,
    Progress,
    Roadmap,
    RoadmapMilestone,
    RoadmapStepProgress,
    UserProfile,
)

logger = logging.getLogger(__name__)
CustomUser = get_user_model()

DOMAIN_ICON_MAP = {
    "UI/UX Design": "uiux.png",
    "VLSI/Chip Design": "vlsi.png",
    "AR/VR Development": "arvr.png",
}
ALLOWED_EMPLOYMENT_TYPES = {"", "FULLTIME", "PARTTIME", "INTERN", "CONTRACTOR"}

_ml_model_cache = None
_ml_model_loaded = False


def _get_interest_model():
    """Lazily load the trained interest classifier without crashing if unavailable."""
    global _ml_model_cache, _ml_model_loaded
    if _ml_model_loaded:
        return _ml_model_cache
    _ml_model_loaded = True
    if joblib is None:
        return None
    model_path = os.path.join(settings.BASE_DIR, "interest_model.pkl")
    try:
        _ml_model_cache = joblib.load(model_path)
    except Exception as exc:
        logger.warning("Could not load interest ML model at %s: %s", model_path, exc)
        _ml_model_cache = None
    return _ml_model_cache


def _attach_domain_icons(domains):
    for domain in domains:
        domain.icon_file = DOMAIN_ICON_MAP.get(domain.DomainName, f"{domain.DomainName}.png")
    return domains


def _get_safe_next_url(request, fallback="dashboard"):
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return fallback


def _mark_progress(user, **fields):
    progress, _ = Progress.objects.get_or_create(user=user)
    changed = False
    for field, value in fields.items():
        if getattr(progress, field) != value:
            setattr(progress, field, value)
            changed = True
    if changed:
        progress.save()
    return progress


# -------------------------
# Authentication Views
# -------------------------
def csrf_failure_view(request, reason=""):
    """Render a themed recovery page when a stale tab submits an outdated CSRF token."""
    logger.warning("CSRF verification failed on %s: %s", request.path, reason)
    return render(request, "csrf_failure.html", {"reason": reason}, status=403)


@never_cache
@csrf_protect
@transaction.atomic
def signup_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    next_url = _get_safe_next_url(request, "")

    if request.method == "POST":
        if (request.POST.get("website") or "").strip():
            logger.warning("Blocked bot signup via honeypot from IP %s", get_client_ip(request))
            return render(
                request,
                "signup.html",
                {"form": CustomUserCreationForm(), "next_url": next_url},
                status=400,
            )

        if is_rate_limited("signup", get_client_ip(request), limit=5, window_seconds=600):
            messages.warning(request, "Too many signup attempts. Please wait a few minutes.")
            return render(
                request,
                "signup.html",
                {"form": CustomUserCreationForm(), "next_url": next_url},
                status=429,
            )

        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Signup successful. You are now logged in.")
            return redirect(_get_safe_next_url(request, "dashboard"))
        messages.warning(request, "Please fix the errors highlighted below.")
    else:
        form = CustomUserCreationForm()

    return render(request, "signup.html", {"form": form, "next_url": next_url})


@never_cache
@csrf_protect
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    next_url = _get_safe_next_url(request, "")

    if request.method == "POST":
        identifier = (request.POST.get("username") or "").strip()
        rate_key = f"{get_client_ip(request)}:{identifier.lower()}"
        if is_rate_limited("login", rate_key, limit=10, window_seconds=300):
            messages.warning(
                request,
                "Too many login attempts. Please wait 5 minutes before trying again.",
            )
            return render(
                request,
                "login.html",
                {"form": LoginForm(), "next_url": next_url},
                status=429,
            )

        password = request.POST.get("password") or ""

        user = authenticate(request, username=identifier, password=password)
        if user is None and identifier:
            matched_user = CustomUser.objects.filter(email__iexact=identifier).first()
            if matched_user:
                user = authenticate(request, username=matched_user.username, password=password)

        if user is not None:
            login(request, user)
            if not request.POST.get("remember"):
                request.session.set_expiry(0)
            return redirect(_get_safe_next_url(request, "dashboard"))

        messages.warning(request, "Invalid username/email or password.")
        return render(request, "login.html", {"form": LoginForm(), "next_url": next_url})

    return render(request, "login.html", {"form": LoginForm(), "next_url": next_url})


def logout_view(request):
    if request.method == "POST":
        logout(request)
        return redirect("login")
    if not request.user.is_authenticated:
        return redirect("login")
    return render(request, "logout.html")


def terms_view(request):
    return render(request, "terms.html")


LANDING_STREAMS = [
    "BCA",
    "BSc IT",
    "BSc Computer Science",
    "BTech Computer Science",
    "BTech IT",
    "BE Computer Science",
    "BE IT",
    "BSc Data Science",
    "BSc AI & ML",
    "BSc Cybersecurity",
    "BCom",
    "BBA",
    "BMS",
    "BA",
]

LANDING_DEFAULT_DOMAINS = [
    "Software Developer",
    "Web Development",
    "AI & ML",
    "Data Science & Analytics",
    "Cybersecurity",
    "Cloud Computing",
    "Cloud Security",
    "DevOps",
    "Mobile App Development",
    "Game Development",
    "UI/UX Design",
    "Blockchain",
    "Big Data Engineering",
    "DBMS",
    "Computer Networking",
    "Embedded Systems",
    "Internet of Things",
    "Robotics",
    "VLSI / Chip Design",
    "AR / VR Development",
    "Digital Marketing",
    "Business Analysis",
    "IT Project Management",
    "Software Testing",
    "Technical Support",
]

LANDING_FAQS = [
    {
        "q": "Do I need to know my career goal already?",
        "a": (
            "No. The interest test is made for students who are unsure. Answer 25 questions "
            "and it shows the three domains that fit you best, then you can explore each one."
        ),
    },
    {
        "q": "How is my roadmap level chosen?",
        "a": (
            "After you take a domain skill test, your score decides whether you start at the "
            "beginner, intermediate or expert roadmap, so you never repeat what you already know."
        ),
    },
    {
        "q": "Is the AI assistant a replacement for a counselor?",
        "a": (
            "No. It gives quick, student-friendly guidance and ideas, but it does not replace "
            "a professional counselor or a teacher who knows you."
        ),
    },
    {
        "q": "Which streams is it for?",
        "a": (
            "It is built for students in computing and related streams such as BCA, BSc IT and "
            "BTech, and anyone curious about a technology career is welcome to try it."
        ),
    },
    {
        "q": "Can I build a resume without finishing the tests?",
        "a": (
            "Yes. The resume builder works on its own, so you can create and update your resume "
            "at any time."
        ),
    },
]


@never_cache
def landing_view(request):
    """Render the public Path Mentor landing page."""
    domains_qs = list(Domain.objects.all().order_by("DomainID"))
    domain_items = (
        [{"id": d.DomainID, "name": d.DomainName} for d in domains_qs]
        if domains_qs
        else [{"id": None, "name": name} for name in LANDING_DEFAULT_DOMAINS]
    )
    interest_q_count = InterestQuestion.objects.count() or 25
    context = {
        "streams_loop": LANDING_STREAMS + LANDING_STREAMS,
        "domains": domain_items,
        "domain_count": len(domain_items),
        "interest_q_count": interest_q_count,
        "faqs": LANDING_FAQS,
    }
    return render(request, "landing.html", context)


# -------------------------
# Core Pages & Profile
# -------------------------
@login_required
def dashboard_view(request):
    from chatbot.models import ChatSession
    from resume_builder.models import Resume

    user = request.user
    progress, _ = Progress.objects.get_or_create(user=user)
    done_count = sum(
        [
            progress.profile_complete,
            progress.test_complete,
            progress.roadmap_complete,
            progress.courses_complete,
            progress.domain_complete,
        ]
    )
    progress_pct = round((done_count / 5) * 100)

    latest_interest = InterestResult.objects.filter(user=user).order_by("-timestamp").first()
    recommended_domains = []
    if latest_interest and latest_interest.recommended_domains:
        ids = [int(x) for x in latest_interest.recommended_domains]
        by_id = {d.DomainID: d for d in Domain.objects.filter(DomainID__in=ids)}
        recommended_domains = [by_id[i] for i in ids if i in by_id]
        _attach_domain_icons(recommended_domains)

    recent_tests = list(
        DomainTestResult.objects.filter(user=user)
        .select_related("domain")
        .order_by("-submitted_at")[:4]
    )

    saved_roadmaps = list(
        Roadmap.objects.filter(user=user).select_related("domain").order_by("-generated_at")[:4]
    )
    for rm in saved_roadmaps:
        lvl = "beginner" if rm.level == "begining" else rm.level
        total_ms = RoadmapMilestone.objects.filter(domain=rm.domain, level=lvl).count()
        done_ms = RoadmapStepProgress.objects.filter(
            user=user, milestone__domain=rm.domain, milestone__level=lvl
        ).count()
        rm.total_steps = total_ms
        rm.completed_steps = done_ms
        rm.pct = round((done_ms / total_ms) * 100) if total_ms else 0

    resume_count = Resume.objects.filter(user=user).count()
    chat_count = ChatSession.objects.filter(user=user).count()
    all_domains = _attach_domain_icons(list(Domain.objects.all().order_by("DomainID")))
    course_count = Course.objects.count()

    if not progress.profile_complete:
        next_step = {
            "title": "Complete Your Academic Profile",
            "desc": "Add your academic scores, graduation stream, and resume to unlock accurate expert-level roadmaps.",
            "url_name": "profile",
            "cta": "Update Profile",
            "icon": "fas fa-user-check",
        }
    elif not progress.test_complete:
        next_step = {
            "title": "Discover Your Best-Fit Domains",
            "desc": "Take the 25-question interest quiz to uncover your top 3 recommended career paths.",
            "url_name": "interest_questions",
            "cta": "Start Interest Quiz",
            "icon": "fas fa-compass",
        }
    elif not progress.domain_complete:
        next_step = {
            "title": "Validate Your Technical Skills",
            "desc": "Test your knowledge in a domain and unlock a personalized Beginner, Intermediate, or Expert roadmap.",
            "url_name": "domain_list",
            "cta": "Choose Domain Test",
            "icon": "fas fa-brain",
        }
    elif not progress.roadmap_complete:
        next_step = {
            "title": "Generate Your Career Roadmap",
            "desc": "Turn your domain score into an actionable step-by-step milestone tracker.",
            "url_name": "domain_result_history",
            "cta": "View Test Results",
            "icon": "fas fa-map-signs",
        }
    elif resume_count == 0:
        next_step = {
            "title": "Build Your ATS Resume",
            "desc": "Create a tailored resume and export a clean, selectable-text ATS PDF.",
            "url_name": "resume_builder:resume_create",
            "cta": "Create Resume",
            "icon": "fas fa-file-alt",
        }
    else:
        next_step = {
            "title": "Explore Personalized Jobs & AI Advice",
            "desc": "Search matching roles and practice interview preparation with the AI Career Counselor.",
            "url_name": "jobs_page",
            "cta": "Browse Jobs",
            "icon": "fas fa-briefcase",
        }

    return render(
        request,
        "dashboard.html",
        {
            "progress": progress,
            "done_count": done_count,
            "progress_pct": progress_pct,
            "recommended_domains": recommended_domains,
            "recent_tests": recent_tests,
            "saved_roadmaps": saved_roadmaps,
            "resume_count": resume_count,
            "chat_count": chat_count,
            "tests_taken_count": DomainTestResult.objects.filter(user=user).count(),
            "all_domains": all_domains,
            "domain_count": len(all_domains),
            "course_count": course_count,
            "next_step": next_step,
        },
    )


_MEDIA_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _delete_stale_media(old_name: str, new_name: str) -> None:
    """Remove superseded uploaded media from storage without breaking the request."""
    if not old_name or old_name == new_name or old_name == "profile_pics/default-avatar.jpg":
        return
    try:
        if default_storage.exists(old_name):
            default_storage.delete(old_name)
    except Exception:
        logger.warning("Could not delete stale media file %s", old_name, exc_info=True)


@login_required
def serve_media(request, path: str):
    """Serve stored profile pictures and resumes with traversal and ownership checks."""
    try:
        norm_path = normalize_media_name(path)
    except SuspiciousFileOperation:
        raise Http404("Invalid media path.")

    if norm_path.startswith("resumes/"):
        owner_path = request.user.resume.name if request.user.resume else ""
        if not request.user.is_staff and owner_path != norm_path:
            raise Http404("File not found.")
    elif norm_path.startswith("profile_pics/"):
        owner_path = request.user.profile_picture.name if request.user.profile_picture else ""
        if not request.user.is_staff and owner_path != norm_path:
            raise Http404("File not found.")
    elif not request.user.is_staff:
        raise Http404("File not found.")

    try:
        file_obj = default_storage.open(norm_path, "rb")
    except FileNotFoundError:
        raise Http404("File not found.")

    ext = os.path.splitext(norm_path)[1].lower()
    content_type = (
        _MEDIA_MIME_TYPES.get(ext)
        or mimetypes.guess_type(norm_path)[0]
        or "application/octet-stream"
    )
    filename = os.path.basename(norm_path)
    as_attachment = ext in {".doc", ".docx"}
    response = FileResponse(
        file_obj,
        as_attachment=as_attachment,
        filename=filename,
        content_type=content_type,
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = (
        "private, no-store" if norm_path.startswith("resumes/") else "private, max-age=3600"
    )
    return response


@login_required
def profile_view(request):
    user = request.user
    user_profile, _ = UserProfile.objects.get_or_create(user=user)

    if request.method == "POST":
        old_pic_name = user.profile_picture.name if user.profile_picture else ""
        old_resume_name = user.resume.name if user.resume else ""
        form = ProfileForm(request.POST, request.FILES, instance=user)
        if form.is_valid():
            updated_user = form.save(commit=False)
            graduation_stream = (form.cleaned_data.get("graduation_stream") or "").strip()
            other_stream = (form.cleaned_data.get("other_graduation_stream") or "").strip()

            if graduation_stream == "Other" and other_stream:
                updated_user.graduation_stream = other_stream
                user_profile.other_graduation_stream = other_stream
            else:
                updated_user.graduation_stream = graduation_stream
                user_profile.other_graduation_stream = ""

            updated_user.save()
            user_profile.save()

            new_pic_name = updated_user.profile_picture.name if updated_user.profile_picture else ""
            new_resume_name = updated_user.resume.name if updated_user.resume else ""
            _delete_stale_media(old_pic_name, new_pic_name)
            _delete_stale_media(old_resume_name, new_resume_name)

            _mark_progress(updated_user, profile_complete=user_profile.is_complete())

            messages.success(request, "Profile updated successfully!")
            return redirect("profile")
        messages.error(request, "There were errors in your form. Please check below.")
    else:
        form = ProfileForm(instance=user)

    context = {
        "form": form,
        "user_profile": user_profile,
        "graduation_stream": user.graduation_stream,
        "other_graduation_stream": user_profile.other_graduation_stream,
    }
    return render(request, "profile.html", context)


@login_required
def assessment_view(request):
    return render(request, "assessment.html")


# -------------------------
# Domains & Knowledge Tests
# -------------------------
@login_required
def domain_list_view(request):
    domains = list(Domain.objects.all().order_by("DomainID"))
    _attach_domain_icons(domains)
    return render(request, "domain_list.html", {"domains": domains})


@login_required
def start_test(request, domain_id):
    domain = get_object_or_404(Domain, DomainID=domain_id)
    all_questions = list(DomainQuestion.objects.filter(Domain=domain))

    if not all_questions:
        messages.warning(
            request, f"No questions are currently available for {domain.DomainName}."
        )
        return redirect("domain_list")

    session_qids = request.session.get("domain_test_questions")
    if session_qids and request.session.get("domain_test_domain") == domain_id:
        order = Case(*[When(DomainQuestionID=pk, then=pos) for pos, pk in enumerate(session_qids)])
        questions = list(
            DomainQuestion.objects.filter(Domain=domain, DomainQuestionID__in=session_qids).order_by(
                order
            )
        )
    else:
        questions = []

    if not questions:
        questions = random.sample(all_questions, min(50, len(all_questions)))
        request.session["domain_test_questions"] = [q.DomainQuestionID for q in questions]
        request.session["domain_test_domain"] = domain_id
        request.session.modified = True

    return render(
        request,
        "domain_test.html",
        {
            "domain": domain,
            "questions": questions,
        },
    )


@login_required
@require_POST
def submit_test(request, domain_id):
    domain = get_object_or_404(Domain, DomainID=domain_id)
    question_ids = request.session.get("domain_test_questions") or []
    if not question_ids or request.session.get("domain_test_domain") != domain_id:
        return JsonResponse(
            {"status": "error", "message": "Test session expired. Please restart the test."},
            status=400,
        )

    order = Case(*[When(DomainQuestionID=pk, then=pos) for pos, pk in enumerate(question_ids)])
    questions = list(
        DomainQuestion.objects.filter(Domain=domain, DomainQuestionID__in=question_ids).order_by(
            order
        )
    )
    if not questions:
        return JsonResponse(
            {"status": "error", "message": "No questions found for this test session."},
            status=400,
        )

    try:
        user_answers = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "message": "Invalid JSON"}, status=400)

    if not isinstance(user_answers, dict):
        return JsonResponse({"status": "error", "message": "Invalid answer payload"}, status=400)

    graded = []
    correct_count = 0

    for question in questions:
        qid = str(question.DomainQuestionID)
        selected = user_answers.get(qid)
        if isinstance(selected, str):
            selected = selected.strip().upper()
        else:
            selected = None
        correct = (question.CorrectAnswer or "").strip().upper()

        is_correct = bool(selected and correct and selected == correct)
        if is_correct:
            correct_count += 1

        graded.append(
            {
                "id": qid,
                "text": question.QuestionText,
                "options": {
                    "A": question.OptionA,
                    "B": question.OptionB,
                    "C": question.OptionC,
                    "D": question.OptionD,
                },
                "selected": selected,
                "correct": correct,
                "explanation": question.Explanation,
                "is_correct": is_correct,
            }
        )

    score = round((correct_count / len(questions)) * 100)

    DomainTestResult.objects.create(
        user=request.user,
        domain=domain,
        score=score,
    )
    _mark_progress(request.user, domain_complete=True)

    request.session["graded_result"] = graded
    request.session["domain_test_score"] = score
    request.session["domain_test_domain"] = domain_id
    request.session.pop("domain_test_questions", None)

    return JsonResponse(
        {
            "status": "success",
            "redirect_url": f"/domain-result/{domain_id}/",
        }
    )


@login_required
def domain_result_view(request, domain_id):
    domain = get_object_or_404(Domain, DomainID=domain_id)
    if request.session.get("domain_test_domain") == domain_id and "graded_result" in request.session:
        graded = request.session.get("graded_result", [])
        score = request.session.get("domain_test_score", 0)
    else:
        latest = (
            DomainTestResult.objects.filter(user=request.user, domain=domain)
            .order_by("-submitted_at")
            .first()
        )
        if not latest:
            messages.info(request, f"Take the {domain.DomainName} test to view your results.")
            return redirect("start_test", domain_id=domain_id)
        graded = []
        score = latest.score

    return render(
        request,
        "domain_result.html",
        {
            "domain": domain,
            "score": score,
            "graded": graded,
        },
    )


@login_required
def domain_result_history_view(request):
    results = (
        DomainTestResult.objects.filter(user=request.user)
        .select_related("domain")
        .order_by("-submitted_at")
    )
    return render(request, "domain_result_history.html", {"results": results})


# -------------------------
# Interest Test & ML Recommender
# -------------------------
def _question_sort_key(question: InterestQuestion):
    match = re.search(r"\d+", question.question_no or "")
    return (int(match.group()) if match else 10**6, question.id)


@login_required
def interest_questions_view(request):
    questions = list(
        InterestQuestion.objects.prefetch_related(
            Prefetch("options", queryset=InterestOption.objects.order_by("option_label"))
        )
    )
    questions.sort(key=_question_sort_key)
    questions = questions[:25]
    if not questions:
        messages.warning(request, "Interest assessment questions are not loaded yet.")
        return redirect("assessment")

    has_previous_result = InterestResult.objects.filter(user=request.user).exists()
    return render(
        request,
        "interest_questions.html",
        {"questions": questions, "has_previous_result": has_previous_result},
    )


@login_required
@require_POST
def save_interest_answer(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "message": "Invalid JSON"}, status=400)

    q_id = data.get("question_id")
    answer = data.get("answer")
    if q_id is None or not isinstance(answer, str) or answer.upper() not in {"A", "B", "C", "D"}:
        return JsonResponse({"status": "error", "message": "Invalid answer payload"}, status=400)

    draft = request.session.get("interest_answers_draft", {})
    draft[str(q_id)] = answer.upper()
    request.session["interest_answers_draft"] = draft
    return JsonResponse({"status": "success"})


def _recommend_domains_from_answers(answers: dict) -> list[int]:
    """Combine direct InterestOption.domain tallies with the trained ML classifier."""
    valid_labels = {"A", "B", "C", "D"}
    cleaned_answers: dict[int, str] = {}
    for qid_raw, label_raw in answers.items():
        try:
            qid = int(qid_raw)
        except (TypeError, ValueError):
            continue
        if isinstance(label_raw, str):
            label = label_raw.strip().upper()
            if label in valid_labels:
                cleaned_answers[qid] = label

    if not cleaned_answers:
        return []

    questions = {
        q.id: q
        for q in InterestQuestion.objects.filter(id__in=cleaned_answers.keys()).prefetch_related(
            Prefetch("options", queryset=InterestOption.objects.select_related("domain"))
        )
    }

    domain_votes: Counter[int] = Counter()
    feature_vector = [0] * 25

    for qid, label in cleaned_answers.items():
        question = questions.get(qid)
        if not question:
            continue
        match = re.search(r"\d+", question.question_no or "")
        if match:
            q_index = int(match.group()) - 1
            if 0 <= q_index < 25:
                feature_vector[q_index] = ord(label) - ord("A")

        for opt in question.options.all():
            if opt.option_label.upper() == label and opt.domain_id:
                domain_votes[opt.domain_id] += 1

    ml_scores: dict[int, float] = {}
    ml_model = _get_interest_model()
    if ml_model is not None and np is not None and hasattr(ml_model, "predict_proba") and hasattr(ml_model, "classes_"):
        try:
            input_array = np.array(feature_vector).reshape(1, -1)
            probabilities = ml_model.predict_proba(input_array)[0]
            for domain_id, prob in zip(ml_model.classes_, probabilities):
                ml_scores[int(domain_id)] = float(prob)
        except Exception as exc:
            logger.warning("Interest ML prediction failed; using option-domain votes: %s", exc)

    existing_domain_ids = set(Domain.objects.values_list("DomainID", flat=True))
    candidate_ids = (set(domain_votes.keys()) | set(ml_scores.keys())) & existing_domain_ids
    ranked = sorted(
        candidate_ids,
        key=lambda did: (domain_votes.get(did, 0), ml_scores.get(did, 0.0), -did),
        reverse=True,
    )
    return ranked[:3]


@login_required
@require_POST
def submit_interest_test(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "message": "Invalid JSON payload"}, status=400)

    answers = data.get("answers") if isinstance(data, dict) else None
    if not isinstance(answers, dict) or not answers:
        return JsonResponse(
            {"status": "error", "message": "Please answer at least one question."}, status=400
        )

    top_domain_ids = _recommend_domains_from_answers(answers)
    if not top_domain_ids:
        return JsonResponse(
            {"status": "error", "message": "No valid answers were provided."}, status=400
        )

    InterestResult.objects.create(
        user=request.user,
        recommended_domains=top_domain_ids,
    )
    _mark_progress(request.user, test_complete=True)

    request.session.pop("interest_answers_draft", None)
    request.session["top_domains"] = top_domain_ids

    return JsonResponse({"status": "success", "redirect_url": "/interest-result/"})


@login_required
def interest_result_view(request):
    result = InterestResult.objects.filter(user=request.user).order_by("-timestamp").first()
    if not result:
        return redirect("interest_questions")

    top_domain_ids = [int(x) for x in result.recommended_domains]
    domains_by_id = {d.DomainID: d for d in Domain.objects.filter(DomainID__in=top_domain_ids)}
    domains = [domains_by_id[did] for did in top_domain_ids if did in domains_by_id]
    _attach_domain_icons(domains)

    attempt_count = InterestResult.objects.filter(user=request.user).count()
    return render(
        request,
        "interest_result.html",
        {
            "domains": domains,
            "latest_result": result,
            "attempt_count": attempt_count,
        },
    )


# -------------------------
# Roadmaps (DB-Driven + Milestone Progress)
# -------------------------
def _compute_roadmap_level(user, score: int) -> str:
    if score < 40:
        return "beginner"
    if score <= 60:
        return "intermediate"
    if (
        user.tenth_percentage is not None
        and user.twelfth_percentage is not None
        and user.tenth_percentage >= 60
        and user.twelfth_percentage >= 60
    ):
        return "expert"
    return "intermediate"


@login_required
def roadmap_view(request, domain_id=None):
    user = request.user

    if domain_id is not None:
        test_result = (
            DomainTestResult.objects.filter(user=user, domain__DomainID=domain_id)
            .select_related("domain")
            .order_by("-submitted_at")
            .first()
        )
        if not test_result:
            messages.error(request, "No test result found for the selected domain.")
            return redirect("domain_result_history")

        domain = test_result.domain
        level = _compute_roadmap_level(user, test_result.score)

        Roadmap.objects.update_or_create(
            user=user,
            domain=domain,
            defaults={"level": level, "generated_at": timezone.now()},
        )
    else:
        selected_domain_param = request.GET.get("domain")
        qs = Roadmap.objects.filter(user=user).select_related("domain")
        roadmap = None
        if selected_domain_param:
            try:
                roadmap = qs.filter(domain__DomainID=int(selected_domain_param)).first()
            except ValueError:
                roadmap = None
        if roadmap is None:
            roadmap = qs.order_by("-generated_at").first()
        if not roadmap:
            messages.info(request, "Take a domain test first to generate your roadmap.")
            return redirect("domain_result_history")
        domain = roadmap.domain
        level = "beginner" if roadmap.level == "begining" else roadmap.level

    _mark_progress(user, roadmap_complete=True)

    user_roadmaps = list(
        Roadmap.objects.filter(user=user).select_related("domain").order_by("-generated_at")
    )
    milestones = list(
        RoadmapMilestone.objects.filter(domain=domain, level=level).order_by("order")
    )
    completed_ids = set(
        RoadmapStepProgress.objects.filter(user=user, milestone__in=milestones).values_list(
            "milestone_id", flat=True
        )
    )
    for ms in milestones:
        ms.is_completed = ms.id in completed_ids

    domain_folder = re.sub(r"[\s/]+", "_", domain.DomainName)
    fallback_template = None
    if not milestones:
        candidate = f"Domains/{domain_folder}/roadmap_single.html"
        try:
            get_template(candidate)
            fallback_template = candidate
        except TemplateDoesNotExist:
            logger.error("Missing roadmap template and DB milestones for: %s", domain.DomainName)
            messages.error(request, f"Roadmap for {domain.DomainName} is currently unavailable.")
            return redirect("domain_result_history")

    return render(
        request,
        "roadmap.html",
        {
            "domain": domain,
            "domain_name": domain.DomainName,
            "domain_folder": domain_folder,
            "level": level,
            "milestones": milestones,
            "completed_count": len(completed_ids),
            "total_milestones": len(milestones),
            "user_roadmaps": user_roadmaps,
            "fallback_template": fallback_template,
        },
    )


@login_required
@require_POST
def toggle_roadmap_milestone(request, milestone_id):
    milestone = get_object_or_404(RoadmapMilestone, id=milestone_id)
    existing = RoadmapStepProgress.objects.filter(user=request.user, milestone=milestone).first()
    if existing:
        existing.delete()
        completed = False
    else:
        RoadmapStepProgress.objects.create(user=request.user, milestone=milestone)
        completed = True

    siblings = RoadmapMilestone.objects.filter(domain=milestone.domain, level=milestone.level)
    total_count = siblings.count()
    completed_count = RoadmapStepProgress.objects.filter(
        user=request.user, milestone__in=siblings
    ).count()

    return JsonResponse(
        {
            "completed": completed,
            "completed_count": completed_count,
            "total_count": total_count,
        }
    )


# -------------------------
# Courses
# -------------------------
@login_required
def courses_view(request):
    domains_qs = Domain.objects.all().order_by("DomainName")
    domains = {d.DomainName: [] for d in domains_qs}
    return render(request, "courses.html", {"domains": domains})


@login_required
def search_courses(request):
    query = (request.GET.get("q") or "").strip()
    domain_param = (request.GET.get("domain") or "").strip()

    courses_qs = Course.objects.all().order_by("title")
    if query:
        courses_qs = courses_qs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(domain__icontains=query)
        )

    results = []
    domain_slug = slugify(domain_param) if domain_param and domain_param.lower() != "all" else ""
    for course in courses_qs:
        if domain_slug:
            if (
                slugify(course.domain) != domain_slug
                and course.domain.strip().lower() != domain_param.lower()
            ):
                continue
        results.append(
            {
                "title": course.title,
                "link": course.link,
                "description": course.description,
                "domain": course.domain,
                "image": course.image or "",
            }
        )
        if len(results) >= 50:
            break

    return JsonResponse({"courses": results})


# -------------------------
# Progress Tracker
# -------------------------
@login_required
def progress_view(request):
    progress, _ = Progress.objects.get_or_create(user=request.user)
    done_count = sum(
        [
            progress.profile_complete,
            progress.test_complete,
            progress.roadmap_complete,
            progress.courses_complete,
            progress.domain_complete,
        ]
    )
    return render(request, "progress.html", {"progress": progress, "done_count": done_count})


@login_required
@require_POST
def update_progress_view(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "message": "Invalid JSON"}, status=400)

    task = data.get("task") if isinstance(data, dict) else None
    task_field_map = {
        "profile": "profile_complete",
        "test": "test_complete",
        "roadmap": "roadmap_complete",
        "courses": "courses_complete",
        "domain": "domain_complete",
    }
    field = task_field_map.get(task)
    if not field:
        return JsonResponse({"status": "error", "message": "Unknown task"}, status=400)

    _mark_progress(request.user, **{field: True})
    return JsonResponse({"status": "success"})


@login_required
@require_POST
def reset_progress_view(request):
    _mark_progress(
        request.user,
        profile_complete=False,
        test_complete=False,
        roadmap_complete=False,
        courses_complete=False,
        domain_complete=False,
    )
    return JsonResponse({"status": "reset"})


# -------------------------
# Jobs Search (SerpApi + Cache + Rate Limit)
# -------------------------
@login_required
def jobs_page_view(request):
    domain_query = (request.GET.get("domain") or "").strip()
    if domain_query:
        initial_domains = [domain_query]
    else:
        try:
            result = (
                InterestResult.objects.filter(user=request.user).order_by("-timestamp").first()
            )
            if result:
                domain_ids = [int(x) for x in (result.recommended_domains or [])]
                initial_domains = list(
                    Domain.objects.filter(DomainID__in=domain_ids).values_list(
                        "DomainName", flat=True
                    )
                )
            else:
                initial_domains = []
        except Exception as exc:
            logger.warning("Failed to load initial domains for jobs page: %s", exc)
            initial_domains = []

    return render(request, "jobs.html", {"initial_domains": initial_domains})


@login_required
def jobs_api_view(request):
    if is_rate_limited("jobs_api", str(request.user.id), limit=30, window_seconds=300):
        return JsonResponse(
            {"error": "Job search rate limit reached. Please wait a few minutes."},
            status=429,
        )

    api_key = (os.getenv("SERPAPI_API_KEY") or "").strip()
    if not api_key:
        return JsonResponse(
            {"error": "Job search service is not configured (missing SERPAPI_API_KEY)."},
            status=503,
        )

    raw_domains = request.GET.get("domains", "")
    domain_queries = [d.strip() for d in raw_domains.split(",") if d.strip()][:5]
    if not domain_queries:
        return JsonResponse({"error": "A domain query is required."}, status=400)

    location = (request.GET.get("location") or "India").strip() or "India"
    employment_type = (request.GET.get("employment_type") or "").strip().upper()
    if employment_type not in ALLOWED_EMPLOYMENT_TYPES:
        return JsonResponse({"error": "Invalid employment_type parameter."}, status=400)

    all_jobs = []
    upstream_failures = 0

    for domain in domain_queries:
        cache_key = (
            f"jobs:v1:{slugify(domain) or 'any'}:"
            f"{slugify(location) or 'india'}:{employment_type or 'all'}"
        )
        cached_jobs = cache.get(cache_key)
        if cached_jobs is not None:
            all_jobs.extend(cached_jobs)
            continue

        query_parts = [domain]
        if employment_type == "INTERN":
            query_parts.append("internship")
        query_parts.append(f"in {location}")

        params = {
            "engine": "google_jobs",
            "q": " ".join(query_parts),
            "api_key": api_key,
            "gl": "in",
            "hl": "en",
        }
        if employment_type:
            params["employment_type"] = employment_type

        try:
            response = requests.get("https://serpapi.com/search.json", params=params, timeout=10)
            response.raise_for_status()
            jobs = response.json().get("jobs_results", [])
            cache.set(cache_key, jobs, timeout=getattr(settings, "JOBS_CACHE_TTL", 1800))
            all_jobs.extend(jobs)
        except requests.RequestException as exc:
            upstream_failures += 1
            safe_err = re.sub(r"api_key=[^&\s]+", "api_key=REDACTED", str(exc))
            logger.warning("Error fetching jobs for '%s': %s", domain, safe_err)

    if upstream_failures == len(domain_queries):
        return JsonResponse(
            {"error": "Unable to fetch job listings right now. Please try again later."},
            status=502,
        )

    random.shuffle(all_jobs)
    return JsonResponse(all_jobs, safe=False)
