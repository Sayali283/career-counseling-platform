from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

import re

from career.models import Domain, DomainTestResult, InterestResult, Roadmap

from .forms import (
    COUNTRY_CODES,
    EducationFormSet,
    ResumeForm,
    ResumeSkillsForm,
    WorkExperienceFormSet,
)
from .models import Resume, TEMPLATE_CONFIG
from .pdf import render_resume_pdf

DOMAIN_SKILL_SUGGESTIONS = {
    "web development": ["HTML5", "CSS3", "JavaScript", "Django", "React", "REST APIs", "PostgreSQL", "Git"],
    "software developer": ["Python", "Java", "Data Structures", "Algorithms", "SQL", "Git", "Unit Testing", "OOP"],
    "ai & ml": ["Python", "NumPy", "Pandas", "Scikit-learn", "TensorFlow", "Machine Learning", "Statistics", "SQL"],
    "data science & analytics": ["Python", "SQL", "Pandas", "Matplotlib", "Excel", "Power BI", "Statistics", "Data Cleaning"],
    "cybersecurity": ["Linux", "Computer Networks", "OWASP Top 10", "Wireshark", "Nmap", "Burp Suite", "Python", "IAM"],
    "cloud security": ["AWS", "IAM", "Cloud Security", "Terraform", "Docker", "Linux", "SIEM", "Networking"],
    "cloud computing": ["AWS", "Azure", "Linux", "Docker", "Networking", "IAM", "CI/CD", "Bash"],
    "devops": ["Docker", "Kubernetes", "CI/CD", "GitHub Actions", "Linux", "Terraform", "Bash", "Monitoring"],
    "ui/ux design": ["Figma", "Wireframing", "Prototyping", "User Research", "Design Systems", "Accessibility", "HTML/CSS"],
    "mobile app development": ["Flutter", "Kotlin", "Swift", "REST APIs", "Firebase", "State Management", "Git"],
    "dbms": ["SQL", "PostgreSQL", "MySQL", "Database Design", "Indexing", "Normalization", "Query Optimization"],
    "big data engineering": ["Python", "SQL", "Apache Spark", "Kafka", "ETL Pipelines", "Hadoop", "Cloud Storage"],
    "business analysis": ["SQL", "Excel", "Power BI", "Requirement Gathering", "UML", "Stakeholder Management", "Agile"],
    "software testing": ["Selenium", "Pytest", "Manual Testing", "Test Cases", "API Testing", "Postman", "Jira", "CI/CD"],
    "computer networking": ["TCP/IP", "DNS", "Routing & Switching", "Wireshark", "Firewalls", "Linux", "Subnetting"],
    "blockchain": ["Solidity", "Smart Contracts", "Web3.js", "Ethereum", "Cryptography", "Node.js", "Git"],
    "internet of things (iot)": ["Embedded C", "Arduino", "Raspberry Pi", "MQTT", "Sensors", "Python", "Networking"],
    "embedded systems": ["C", "C++", "Microcontrollers", "RTOS", "UART/SPI/I2C", "PCB Basics", "Debugging"],
    "robotics": ["Python", "C++", "ROS", "Control Systems", "Sensors", "Computer Vision", "Kinematics"],
    "vlsi/chip design": ["Verilog", "SystemVerilog", "Digital Logic", "FPGA", "CMOS", "Static Timing Analysis", "ASIC"],
    "technical support": ["Troubleshooting", "Windows/Linux", "Networking", "Ticketing Systems", "SQL Basics", "Communication"],
    "game development": ["C#", "Unity", "Unreal Engine", "Game Physics", "3D Math", "Shaders", "Git"],
    "ar/vr development": ["Unity", "C#", "ARKit/ARCore", "OpenXR", "3D Modeling", "Spatial Audio", "UX Design"],
    "digital marketing": ["SEO", "Google Analytics", "Content Strategy", "Social Media", "Meta Ads", "Copywriting", "Email Marketing"],
    "it project management": ["Agile", "Scrum", "Jira", "Risk Management", "Sprint Planning", "Communication", "Roadmapping"],
}
DEFAULT_SUGGESTED_SKILLS = ["Python", "JavaScript", "HTML/CSS", "SQL", "Git", "REST APIs", "Problem Solving", "Communication"]


def _get_suggested_skills(user):
    """Return personalized skill suggestions based on latest domain test, interest match, or roadmap."""
    domain_name = ""
    latest_domain_test = (
        DomainTestResult.objects.filter(user=user)
        .select_related("domain")
        .order_by("-submitted_at")
        .first()
    )
    if latest_domain_test and latest_domain_test.domain:
        domain_name = latest_domain_test.domain.DomainName

    if not domain_name:
        latest_interest = InterestResult.objects.filter(user=user).order_by("-timestamp").first()
        ids = [int(x) for x in (latest_interest.recommended_domains or [])] if latest_interest else []
        if ids:
            dom = Domain.objects.filter(DomainID=ids[0]).first()
            if dom:
                domain_name = dom.DomainName

    if not domain_name:
        roadmap = Roadmap.objects.filter(user=user).select_related("domain").order_by("-generated_at").first()
        if roadmap and roadmap.domain:
            domain_name = roadmap.domain.DomainName

    if domain_name:
        skills = DOMAIN_SKILL_SUGGESTIONS.get(domain_name.lower(), DEFAULT_SUGGESTED_SKILLS)
        return domain_name, skills
    return "Core Tech", DEFAULT_SUGGESTED_SKILLS


def _build_personal_initial(user):
    """Pre-fill Step 1 fields from CustomUser and UserProfile when available."""
    initial = {
        "full_name": getattr(user, "full_name", "") or "",
        "email": getattr(user, "email", "") or "",
    }
    profile = getattr(user, "userprofile", None)
    if not profile:
        return initial

    raw_phone = (getattr(profile, "phone", "") or "").strip()
    if raw_phone:
        known_codes = sorted((c[0] for c in COUNTRY_CODES), key=len, reverse=True)
        for code in known_codes:
            if raw_phone.startswith(code):
                initial["country_code"] = code
                raw_phone = raw_phone[len(code):].strip()
                break
        digits = re.sub(r"\D", "", raw_phone)[:15]
        if digits:
            initial["phone"] = digits

    raw_addr = " ".join((getattr(profile, "address", "") or "").split())
    if raw_addr and len(raw_addr) <= 120:
        initial["location"] = raw_addr

    return initial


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
        form = ResumeForm(initial=_build_personal_initial(request.user))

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
    suggested_domain_label, suggested_skills = _get_suggested_skills(request.user)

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
        {
            "form": form,
            "resume": resume,
            "suggested_domain_label": suggested_domain_label,
            "suggested_skills": suggested_skills,
        },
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
