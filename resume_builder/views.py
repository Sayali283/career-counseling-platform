from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .forms import (
    EducationFormSet,
    ResumeForm,
    ResumeSkillsForm,
    WorkExperienceFormSet,
)
from .models import Resume, TEMPLATE_CONFIG
from .pdf import render_resume_pdf


@login_required
def create_resume(request):
    """Step 1: Create a new resume with personal information."""
    if request.method == "POST":
        form = ResumeForm(request.POST)
        if form.is_valid():
            resume = form.save(commit=False)
            resume.user = request.user
            resume.save()
            return redirect("resume_builder:resume_education", resume_id=resume.id)
    else:
        form = ResumeForm(
            initial={
                "full_name": request.user.full_name,
                "email": request.user.email,
            }
        )

    return render(request, "resume_builder/create_personal.html", {"form": form})


@login_required
def edit_personal(request, resume_id):
    """Step 1 (Edit mode): Update personal information on an existing resume."""
    resume = get_object_or_404(Resume, id=resume_id, user=request.user)
    if request.method == "POST":
        form = ResumeForm(request.POST, instance=resume)
        if form.is_valid():
            form.save()
            return redirect("resume_builder:resume_education", resume_id=resume.id)
    else:
        form = ResumeForm(instance=resume)

    return render(
        request,
        "resume_builder/create_personal.html",
        {"form": form, "resume": resume},
    )


def _format_pct(value):
    if value is None:
        return ""
    text = f"{value}".rstrip("0").rstrip(".")
    return f"{text}%" if text else ""


def _build_profile_education_presets(user):
    """Build optional education presets from saved academic profile fields."""
    presets = []
    stream = (getattr(user, "graduation_stream", "") or "").strip()
    if stream == "Other":
        profile = getattr(user, "userprofile", None)
        stream = (getattr(profile, "other_graduation_stream", "") or "").strip() or "Graduation"

    grad_pct = getattr(user, "graduation_percentage", None)
    grad_year = getattr(user, "graduation_year", None)
    if stream or grad_pct is not None or grad_year:
        presets.append(
            {
                "level": "graduation",
                "degree": stream,
                "institution": "",
                "year": str(grad_year) if grad_year else "",
                "grade": _format_pct(grad_pct),
            }
        )

    twelfth_pct = getattr(user, "twelfth_percentage", None)
    if twelfth_pct is not None:
        presets.append(
            {
                "level": "higher_secondary",
                "degree": "",
                "institution": "",
                "year": "",
                "grade": _format_pct(twelfth_pct),
            }
        )

    tenth_pct = getattr(user, "tenth_percentage", None)
    if tenth_pct is not None:
        presets.append(
            {
                "level": "secondary",
                "degree": "",
                "institution": "",
                "year": "",
                "grade": _format_pct(tenth_pct),
            }
        )
    return presets


@login_required
def resume_education(request, resume_id):
    """Step 2: Education details with dynamic formset."""
    resume = get_object_or_404(Resume, id=resume_id, user=request.user)

    if request.method == "POST":
        formset = EducationFormSet(request.POST, instance=resume)
        if formset.is_valid():
            formset.save()
            return redirect("resume_builder:resume_experience", resume_id=resume.id)
    else:
        formset = EducationFormSet(instance=resume)

    return render(
        request,
        "resume_builder/create_education.html",
        {
            "formset": formset,
            "resume": resume,
            "profile_education_presets": _build_profile_education_presets(request.user),
        },
    )


@login_required
def resume_experience(request, resume_id):
    """Step 3: Work experience details with dynamic formset."""
    resume = get_object_or_404(Resume, id=resume_id, user=request.user)

    if request.method == "POST":
        formset = WorkExperienceFormSet(request.POST, instance=resume)
        if formset.is_valid():
            formset.save()
            return redirect("resume_builder:resume_skills", resume_id=resume.id)
    else:
        formset = WorkExperienceFormSet(instance=resume)

    return render(
        request,
        "resume_builder/create_experience.html",
        {"formset": formset, "resume": resume},
    )


@login_required
def resume_skills(request, resume_id):
    """Step 4: Skills, projects, and certifications."""
    resume = get_object_or_404(Resume, id=resume_id, user=request.user)

    if request.method == "POST":
        form = ResumeSkillsForm(request.POST, instance=resume)
        if form.is_valid():
            form.save()
            return redirect("resume_builder:resume_view", pk=resume.id)
    else:
        form = ResumeSkillsForm(instance=resume)

    return render(
        request,
        "resume_builder/create_skills.html",
        {"form": form, "resume": resume},
    )


@login_required
def resume_list(request):
    resumes = Resume.objects.filter(user=request.user).order_by("-created_at")
    return render(request, "resume_builder/list.html", {"resumes": resumes})


@login_required
def resume_view(request, pk):
    resume = get_object_or_404(Resume, id=pk, user=request.user)
    return render(
        request,
        "resume_builder/view.html",
        {
            "resume": resume,
            "template_config": TEMPLATE_CONFIG,
        },
    )


@login_required
def edit_resume(request, pk):
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    return redirect("resume_builder:resume_edit_personal", resume_id=resume.id)


@login_required
@require_POST
def change_template(request, pk):
    """AJAX view to change resume template."""
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    new_template = request.POST.get("template")

    if new_template in dict(Resume.TEMPLATE_CHOICES):
        resume.template = new_template
        resume.save()
        return JsonResponse(
            {
                "success": True,
                "message": f"Template changed to {dict(Resume.TEMPLATE_CHOICES)[new_template]}",
                "template": new_template,
            }
        )

    return JsonResponse({"success": False, "error": "Invalid template"}, status=400)


@login_required
@require_POST
def delete_resume(request, pk):
    """Delete a resume belonging to the authenticated user."""
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    resume.delete()
    return redirect("resume_builder:resume_list")


@login_required
def download_resume_pdf(request, pk):
    """Generate and download a selectable-text ATS-friendly PDF for the resume."""
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    pdf_bytes = render_resume_pdf(resume)
    filename = f"{slugify(resume.full_name) or 'resume'}-Resume.pdf"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
