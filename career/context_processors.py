from career.models import Progress


def pathmentor_context(request):
    """Provide consistent sidebar progress telemetry, initials, and nav state across views."""
    path = request.path or ""
    if path.startswith("/interest") or path.startswith("/assessment"):
        section = "test"
    elif path.startswith("/domain"):
        section = "domains"
    elif path.startswith("/roadmap") or path.startswith("/generate-roadmap"):
        section = "roadmap"
    elif path.startswith("/jobs"):
        section = "jobs"
    elif path.startswith("/resume"):
        section = "resume"
    elif path.startswith("/chatbot"):
        section = "chat"
    else:
        section = "dashboard"

    done_count = 0
    initials = "PM"
    if getattr(request, "user", None) and request.user.is_authenticated:
        progress = Progress.objects.filter(user=request.user).first()
        if progress:
            done_count = sum(
                [
                    progress.profile_complete,
                    progress.test_complete,
                    progress.roadmap_complete,
                    progress.courses_complete,
                    progress.domain_complete,
                ]
            )
        display_name = (getattr(request.user, "full_name", "") or "").strip() or (
            getattr(request.user, "username", "") or "PM"
        )
        parts = [p for p in display_name.split() if p]
        if len(parts) >= 2:
            initials = (parts[0][0] + parts[1][0]).upper()
        else:
            initials = display_name[:2].upper()

    return {
        "pm_done_count": done_count,
        "pm_progress_pct": round((done_count / 5) * 100),
        "pm_initials": initials,
        "pm_nav_section": section,
    }
