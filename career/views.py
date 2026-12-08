import json
import logging
import os
import random
import re
from collections import Counter

import joblib
import numpy as np
import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Case, Prefetch, Q, When
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template import TemplateDoesNotExist
from django.template.loader import get_template
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .forms import CustomUserCreationForm, LoginForm, ProfileForm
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
@transaction.atomic
def signup_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Signup successful. You are now logged in.")
            return redirect("dashboard")
    else:
        form = CustomUserCreationForm()

    return render(request, "signup.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        identifier = (request.POST.get("username") or "").strip()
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
        return render(request, "login.html", {"form": LoginForm()})

    return render(request, "login.html", {"form": LoginForm()})


def logout_view(request):
    if request.method == "POST":
        logout(request)
        return redirect("login")
    if not request.user.is_authenticated:
        return redirect("login")
    return render(request, "logout.html")


def terms_view(request):
    return render(request, "terms.html")


# -------------------------
# Core Pages & Profile
# -------------------------
@login_required
def dashboard_view(request):
    return render(request, "dashboard.html")


@login_required
def profile_view(request):
    user = request.user
    user_profile, _ = UserProfile.objects.get_or_create(user=user)

    if request.method == "POST":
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
def domain_test_view(request, domain_id):
    return redirect("start_test", domain_id=domain_id)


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

    DomainTestResult.objects.update_or_create(
        user=request.user,
        domain=domain,
        defaults={"score": score},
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
        latest = DomainTestResult.objects.filter(user=request.user, domain=domain).first()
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
    return render(request, "interest_questions.html", {"questions": questions})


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
    if ml_model is not None and hasattr(ml_model, "predict_proba") and hasattr(ml_model, "classes_"):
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
    if InterestResult.objects.filter(user=request.user).exists():
        return JsonResponse(
            {
                "status": "error",
                "message": "You have already taken the Interest Test.",
                "redirect_url": "/interest-result/",
            },
            status=403,
        )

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
    try:
        result = InterestResult.objects.get(user=request.user)
        top_domain_ids = [int(x) for x in result.recommended_domains]
    except InterestResult.DoesNotExist:
        return redirect("interest_questions")

    domains_by_id = {
        d.DomainID: d for d in Domain.objects.filter(DomainID__in=top_domain_ids)
    }
    domains = [domains_by_id[did] for did in top_domain_ids if did in domains_by_id]
    _attach_domain_icons(domains)

    return render(request, "interest_result.html", {"domains": domains})


# -------------------------
# Roadmaps
# -------------------------
@login_required
def roadmap_view(request, domain_id=None):
    user = request.user

    if domain_id is not None:
        try:
            test_result = DomainTestResult.objects.select_related("domain").get(
                user=user, domain__DomainID=domain_id
            )
        except DomainTestResult.DoesNotExist:
            messages.error(request, "No test result found for the selected domain.")
            return redirect("domain_result_history")

        domain = test_result.domain
        score = test_result.score

        if score < 40:
            level = "beginner"
        elif score <= 60:
            level = "intermediate"
        elif (
            user.tenth_percentage is not None
            and user.twelfth_percentage is not None
            and user.tenth_percentage >= 60
            and user.twelfth_percentage >= 60
        ):
            level = "expert"
        else:
            level = "intermediate"

        Roadmap.objects.update_or_create(
            user=user,
            defaults={"domain": domain, "level": level},
        )
    else:
        try:
            roadmap = Roadmap.objects.select_related("domain").get(user=user)
        except Roadmap.DoesNotExist:
            messages.info(request, "Take a domain test first to generate your roadmap.")
            return redirect("domain_result_history")
        domain = roadmap.domain
        level = "beginner" if roadmap.level == "begining" else roadmap.level

    _mark_progress(user, roadmap_complete=True)
    domain_folder = re.sub(r"[\s/]+", "_", domain.DomainName)
    template_path = f"Domains/{domain_folder}/roadmap_single.html"
    try:
        get_template(template_path)
    except TemplateDoesNotExist:
        logger.error("Missing roadmap template: %s", template_path)
        messages.error(request, f"Roadmap for {domain.DomainName} is currently unavailable.")
        return redirect("domain_result_history")

    return render(
        request,
        "roadmap.html",
        {
            "domain_name": domain.DomainName,
            "domain_folder": domain_folder,
            "level": level,
        },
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
# Jobs Search (SerpApi)
# -------------------------
@login_required
def jobs_page_view(request):
    domain_query = (request.GET.get("domain") or "").strip()
    if domain_query:
        initial_domains = [domain_query]
    else:
        try:
            result = InterestResult.objects.get(user=request.user)
            domain_ids = [int(x) for x in (result.recommended_domains or [])]
            initial_domains = list(
                Domain.objects.filter(DomainID__in=domain_ids).values_list("DomainName", flat=True)
            )
        except InterestResult.DoesNotExist:
            initial_domains = []
        except Exception as exc:
            logger.warning("Failed to load initial domains for jobs page: %s", exc)
            initial_domains = []

    return render(request, "jobs.html", {"initial_domains": initial_domains})


@login_required
def jobs_api_view(request):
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
            all_jobs.extend(jobs)
        except requests.RequestException as exc:
            upstream_failures += 1
            logger.warning("Error fetching jobs for '%s': %s", domain, exc)

    if upstream_failures == len(domain_queries):
        return JsonResponse(
            {"error": "Unable to fetch job listings right now. Please try again later."},
            status=502,
        )

    random.shuffle(all_jobs)
    return JsonResponse(all_jobs, safe=False)
