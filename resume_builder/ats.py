import re
from typing import Any

# Canonical skill suggestions shared by Step 4 chip picker and Job Matcher vocabulary.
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

EXTRA_SKILL_TERMS = [
    "TypeScript", "Next.js", "Node.js", "Express", "Flask", "FastAPI", "Spring Boot",
    "GraphQL", "MongoDB", "Redis", "Tailwind CSS", "Bootstrap", "Microservices",
    "GCP", "Google Cloud", "PyTorch", "NLP", "Deep Learning", "Tableau", "GitHub",
    "HTML", "CSS", "PHP", "Ruby", "Go", "Rust", "C++", "C#", "ASP.NET", "JSON",
    "OAuth", "JWT", "Automation", "Cloud", "Testing", "Deployment", "Leadership",
]

SKILL_ALIASES = {
    "js": ["javascript"],
    "javascript": ["js"],
    "ts": ["typescript"],
    "typescript": ["ts"],
    "postgres": ["postgresql"],
    "postgresql": ["postgres"],
    "html5": ["html", "html/css"],
    "html": ["html5", "html/css"],
    "css3": ["css", "html/css"],
    "css": ["css3", "html/css"],
    "html/css": ["html", "css", "html5", "css3"],
    "rest api": ["rest apis", "restful api", "rest"],
    "rest apis": ["rest api", "restful api", "rest"],
    "ml": ["machine learning"],
    "machine learning": ["ml"],
    "ai": ["ai & ml", "artificial intelligence"],
    "ci/cd": ["cicd", "github actions", "continuous integration"],
    "aws": ["amazon web services"],
    "gcp": ["google cloud", "google cloud platform"],
    "google cloud": ["gcp"],
    "networking": ["computer networks", "tcp/ip"],
    "computer networks": ["networking", "tcp/ip"],
    "sql basics": ["sql"],
    "mysql": ["sql"],
}

ACTION_VERBS = {
    "achieved", "analyzed", "architected", "automated", "built", "collaborated",
    "configured", "created", "debugged", "delivered", "deployed", "designed",
    "developed", "devised", "engineered", "enhanced", "established", "evaluated",
    "executed", "expanded", "facilitated", "forecasted", "generated", "implemented",
    "improved", "increased", "integrated", "launched", "led", "maintained",
    "managed", "migrated", "modeled", "monitored", "optimized", "orchestrated",
    "organized", "performed", "planned", "presented", "produced", "programmed",
    "published", "reduced", "refactored", "researched", "resolved", "revamped",
    "scaled", "secured", "shipped", "simplified", "solved", "streamlined",
    "tested", "trained", "transformed", "troubleshot", "upgraded", "validated",
}

JD_STOPWORDS = {
    "about", "above", "across", "after", "all", "also", "and", "any", "are", "as", "at",
    "be", "been", "being", "best", "between", "both", "but", "by", "can", "candidate",
    "candidates", "company", "create", "creating", "day", "degree", "description", "detail",
    "details", "develop", "developer", "development", "different", "during", "each",
    "education", "engineer", "engineering", "ensure", "environment", "equal", "etc",
    "excellent", "experience", "experienced", "fast", "field", "focus", "for", "from",
    "full", "good", "great", "growth", "hands", "have", "having", "help", "high", "hiring",
    "ideal", "including", "industry", "intern", "internship", "into", "job", "join",
    "junior", "key", "knowledge", "learn", "learning", "level", "looking", "make", "may",
    "minimum", "more", "most", "must", "need", "new", "nice", "one", "only", "open",
    "opportunity", "our", "out", "over", "own", "part", "passion", "passionate", "plus",
    "position", "preferred", "problem", "product", "products", "project", "projects",
    "proven", "qualifications", "quality", "real", "related", "relevant", "require",
    "required", "requirements", "responsibilities", "responsibility", "responsible",
    "role", "same", "seek", "seeking", "senior", "should", "skill", "skills", "solid",
    "solutions", "some", "stack", "strong", "student", "students", "support", "system",
    "systems", "tasks", "team", "teams", "tech", "technical", "technologies", "technology",
    "that", "the", "their", "them", "these", "they", "this", "through", "time", "tools",
    "understand", "understanding", "under", "using", "very", "want", "well", "what",
    "when", "where", "which", "while", "who", "will", "with", "within", "work", "working",
    "world", "would", "write", "writing", "year", "years", "you", "your",
}


def _build_vocabulary() -> list[str]:
    seen = set()
    vocab = []
    for skills in DOMAIN_SKILL_SUGGESTIONS.values():
        for skill in skills:
            low = skill.lower()
            if low not in seen:
                seen.add(low)
                vocab.append(skill)
    for skill in EXTRA_SKILL_TERMS:
        low = skill.lower()
        if low not in seen:
            seen.add(low)
            vocab.append(skill)
    # Match longer phrases before shorter tokens (e.g., "Cloud Security" before "Cloud")
    vocab.sort(key=lambda s: len(s), reverse=True)
    return vocab


CANONICAL_VOCAB = _build_vocabulary()


def _contains_term(corpus_lower: str, term: str) -> bool:
    low = term.lower().strip()
    if not low:
        return False
    if len(low) == 1:
        pattern = rf"(?:^|[\s,;/|(]){re.escape(low)}(?:$|[\s,;/|)])"
    else:
        pattern = rf"(?<![a-z0-9_]){re.escape(low)}(?![a-z0-9_])"
    return re.search(pattern, corpus_lower) is not None


def _term_matches_corpus(corpus_lower: str, term: str) -> bool:
    if _contains_term(corpus_lower, term):
        return True
    for alias in SKILL_ALIASES.get(term.lower(), ()):
        if _contains_term(corpus_lower, alias):
            return True
    return False


def _resume_corpus(resume) -> str:
    parts = [
        resume.full_name or "",
        resume.headline or "",
        resume.location or "",
        resume.summary or "",
        resume.skills or "",
        resume.projects or "",
        resume.certifications or "",
    ]
    for edu in resume.educations.all():
        parts.extend([edu.get_level_display(), edu.degree or "", edu.institution or "", edu.grade or ""])
    for exp in resume.experiences.all():
        parts.extend([exp.job_title or "", exp.company or "", exp.description or ""])
    return " ".join(p for p in parts if p).strip()


def evaluate_resume_ats(resume) -> dict[str, Any]:
    """Compute a deterministic 0-100 ATS readiness breakdown and actionable tips."""
    educations = list(resume.educations.all())
    experiences = list(resume.experiences.all())
    skill_groups = resume.parsed_skill_groups()
    all_skills = [item for group in skill_groups for item in group.get("items", [])]
    projects = resume.parsed_projects()
    certifications = resume.parsed_certifications()
    links = resume.profile_links()

    checks = []

    # 1. Header & Contact (20 pts)
    header_score = 0
    header_missing = []
    if (resume.full_name or "").strip() and (resume.email or "").strip() and (resume.phone or "").strip():
        header_score += 10
    else:
        header_missing.append("complete contact details")
    if (resume.headline or "").strip():
        header_score += 5
    else:
        header_missing.append("a target role headline")
    if (resume.location or "").strip() or links:
        header_score += 5
    else:
        header_missing.append("your city or LinkedIn/GitHub link")
    checks.append({
        "key": "header",
        "title": "Contact & Header",
        "earned": header_score,
        "max": 20,
        "passed": header_score == 20,
        "tip": "Great header with role & contact details." if header_score == 20 else f"Add {', '.join(header_missing)}.",
        "step_label": "Edit Step 1",
        "url_name": "resume_builder:resume_edit_personal",
        "url_kwarg": "resume_id",
    })

    # 2. Professional Summary (15 pts)
    summary_words = [w for w in (resume.summary or "").split() if w]
    if len(summary_words) >= 12:
        summary_score = 15 if len(summary_words) <= 95 else 11
        summary_tip = (
            "Concise, focused professional summary."
            if summary_score == 15
            else "Tighten your summary to under ~90 words for quick recruiter scanning."
        )
    elif summary_words:
        summary_score = 7
        summary_tip = "Expand your summary to 15–60 words mentioning your target role and top strengths."
    else:
        summary_score = 0
        summary_tip = "Add a 2–3 sentence Professional Summary aligned with your target domain."
    checks.append({
        "key": "summary",
        "title": "Professional Summary",
        "earned": summary_score,
        "max": 15,
        "passed": summary_score == 15,
        "tip": summary_tip,
        "step_label": "Edit Step 1",
        "url_name": "resume_builder:resume_edit_personal",
        "url_kwarg": "resume_id",
    })

    # 3. Education (15 pts)
    edu_score = 0
    if any((e.institution or "").strip() and (e.year or "").strip() for e in educations):
        edu_score += 10
        if any((e.grade or "").strip() or (e.degree or "").strip() for e in educations):
            edu_score += 5
    edu_tip = (
        "Education history is structured clearly."
        if edu_score == 15
        else ("Add percentage/CGPA or degree/stream details." if edu_score else "Add at least one education entry.")
    )
    checks.append({
        "key": "education",
        "title": "Education History",
        "earned": edu_score,
        "max": 15,
        "passed": edu_score == 15,
        "tip": edu_tip,
        "step_label": "Edit Step 2",
        "url_name": "resume_builder:resume_education",
        "url_kwarg": "resume_id",
    })

    # 4. Skills Depth (20 pts)
    skill_count = len(all_skills)
    if skill_count >= 6:
        skills_score = 15
    elif skill_count >= 3:
        skills_score = 10
    elif skill_count >= 1:
        skills_score = 5
    else:
        skills_score = 0

    has_grouped_skills = any(g.get("label") for g in skill_groups)
    if skill_count >= 8 or (skill_count >= 4 and has_grouped_skills):
        skills_score += 5

    if skills_score == 20:
        skills_tip = f"{skill_count} clear ATS-scannable skills listed."
    elif skill_count < 6:
        skills_tip = f"Add more relevant technical skills (currently {skill_count}; aim for 6–12)."
    else:
        skills_tip = "Add 2+ more relevant tools or group skills (e.g., Languages: Python, SQL)."
    checks.append({
        "key": "skills",
        "title": "Technical Skills",
        "earned": skills_score,
        "max": 20,
        "passed": skills_score == 20,
        "tip": skills_tip,
        "step_label": "Edit Step 4",
        "url_name": "resume_builder:resume_skills",
        "url_kwarg": "resume_id",
    })

    # 5. Projects & Experience Impact (20 pts)
    impact_score = 0
    if experiences or len(projects) >= 2:
        impact_score += 10
    elif projects:
        impact_score += 6

    impact_lines = [exp.description or "" for exp in experiences]
    impact_lines.extend(
        f"{p.get('title', '')} {p.get('detail', '')}".strip() for p in projects
    )
    combined_impact = " ".join(impact_lines).lower()
    words_in_impact = set(re.findall(r"[a-z]+", combined_impact))
    has_action_verbs = bool(words_in_impact & ACTION_VERBS)
    has_metrics = bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:%|x|\+|ms|s|k|m|users|apis?|pages?|tests?)\b", combined_impact))

    if has_action_verbs and has_metrics:
        impact_score += 10
    elif has_action_verbs or (experiences and any((e.description or "").strip() for e in experiences)) or len(projects) >= 2:
        impact_score += 6
    elif combined_impact.strip():
        impact_score += 3

    impact_score = min(20, impact_score)
    if impact_score >= 18:
        impact_tip = "Strong project/experience impact with action verbs."
    elif not experiences and not projects:
        impact_tip = "Add internships/experience or at least 2 projects describing what you built."
    elif not has_action_verbs:
        impact_tip = "Start project/experience lines with action verbs (Built, Designed, Deployed, Automated)."
    else:
        impact_tip = "Add measurable results (e.g., '30% faster queries' or 'served 500+ users') to stand out."
    checks.append({
        "key": "impact",
        "title": "Projects & Experience",
        "earned": impact_score,
        "max": 20,
        "passed": impact_score >= 18,
        "tip": impact_tip,
        "step_label": "Edit Projects" if not experiences else "Edit Experience",
        "url_name": "resume_builder:resume_skills" if not experiences else "resume_builder:resume_experience",
        "url_kwarg": "resume_id",
    })

    # 6. Certifications & Profile Links (10 pts)
    depth_score = 0
    if certifications:
        depth_score += 5
    if len(links) >= 2:
        depth_score += 5
    elif len(links) == 1:
        depth_score += 3
    if depth_score == 10:
        depth_tip = "Certifications and online profile links look complete."
    elif not certifications and len(links) < 2:
        depth_tip = "Add certifications/achievements and both GitHub & LinkedIn links."
    elif not certifications:
        depth_tip = "Add relevant courses, hackathons, or certifications in Step 4."
    else:
        depth_tip = "Add another profile link (GitHub/Portfolio alongside LinkedIn) in Step 1."
    checks.append({
        "key": "depth",
        "title": "Links & Certifications",
        "earned": depth_score,
        "max": 10,
        "passed": depth_score == 10,
        "tip": depth_tip,
        "step_label": "Edit Step 4" if not certifications else "Edit Step 1",
        "url_name": "resume_builder:resume_skills" if not certifications else "resume_builder:resume_edit_personal",
        "url_kwarg": "resume_id",
    })

    total = sum(c["earned"] for c in checks)
    if total >= 85:
        badge_label, badge_class = "Excellent", "ok"
    elif total >= 65:
        badge_label, badge_class = "Strong", "brand"
    elif total >= 45:
        badge_label, badge_class = "Fair", "warn"
    else:
        badge_label, badge_class = "Needs Work", "bad"

    tips = [c for c in checks if not c["passed"]][:4]
    return {
        "score": total,
        "badge_label": badge_label,
        "badge_class": badge_class,
        "checks": checks,
        "tips": tips,
    }


def _extract_jd_keywords(job_text: str, job_title: str = "") -> list[str]:
    """Extract canonical tech/domain keywords plus high-signal fallback JD terms."""
    combined = f"{job_title}\n{job_text}".strip()
    lower = combined.lower()

    found = []
    seen_lower = set()
    scan_lower = lower

    for skill in CANONICAL_VOCAB:
        if _contains_term(scan_lower, skill):
            key = skill.lower()
            aliases = {a.lower() for a in SKILL_ALIASES.get(key, ())}
            if key in seen_lower or (aliases & seen_lower):
                continue
            seen_lower.add(key)
            seen_lower.update(aliases)
            found.append(skill)
            # Remove matched multi-word phrase so sub-terms aren't double-counted unless repeated elsewhere
            if " " in key or "/" in key:
                scan_lower = re.sub(
                    rf"(?<![a-z0-9_]){re.escape(key)}(?![a-z0-9_])",
                    " ",
                    scan_lower,
                )

    # Also capture uppercase technical acronyms (e.g., JWT, RBAC, CRUD, SSR, API) not already listed
    for acronym in re.findall(r"\b[A-Z][A-Z0-9]{1,7}\b", combined):
        key = acronym.lower()
        if key in seen_lower or key in {"the", "and", "for", "with", "you", "our", "jd", "ctc", "lpa", "hr"}:
            continue
        if any(key in existing.lower().split() for existing in found):
            continue
        seen_lower.add(key)
        found.append(acronym)

    # If the JD is non-tech or sparse in canonical skills, extract repeated meaningful nouns/terms
    if len(found) < 4:
        counts: dict[str, int] = {}
        display_case: dict[str, str] = {}
        for tok in re.findall(r"\b[A-Za-z][A-Za-z0-9+#.-]{2,24}\b", combined):
            low = tok.lower().strip(".-")
            if len(low) < 3 or low in JD_STOPWORDS or low in seen_lower:
                continue
            counts[low] = counts.get(low, 0) + 1
            display_case.setdefault(low, tok.strip(".-"))
        ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        for low, _freq in ranked:
            if len(found) >= 12:
                break
            seen_lower.add(low)
            found.append(display_case[low])

    return found[:24]


def match_resume_to_job(resume, job_text: str, job_title: str = "") -> dict[str, Any]:
    """Compare a resume against a target job description and return match breakdown."""
    corpus_lower = _resume_corpus(resume).lower()
    jd_keywords = _extract_jd_keywords(job_text, job_title=job_title)

    if not jd_keywords:
        return {
            "match_pct": 0,
            "badge_label": "No Keywords Found",
            "badge_class": "warn",
            "matched_keywords": [],
            "missing_keywords": [],
            "total_keywords": 0,
            "headline_aligned": False,
            "recommendation": "Paste the Requirements / Skills section of a job description for accurate keyword matching.",
        }

    matched = []
    missing = []
    for kw in jd_keywords:
        if _term_matches_corpus(corpus_lower, kw):
            matched.append(kw)
        else:
            missing.append(kw)

    match_pct = round((len(matched) / len(jd_keywords)) * 100)

    headline_tokens = {
        t for t in re.findall(r"[a-z0-9+#]+", (job_title or "").lower())
        if len(t) >= 3 and t not in JD_STOPWORDS
    }
    resume_title_tokens = {
        t for t in re.findall(
            r"[a-z0-9+#]+",
            f"{resume.headline or ''} {' '.join(e.job_title or '' for e in resume.experiences.all())}".lower(),
        )
        if len(t) >= 3
    }
    headline_aligned = bool(headline_tokens and (headline_tokens & resume_title_tokens))

    if match_pct >= 75:
        badge_label, badge_class = "Great Match", "ok"
        rec = (
            "Strong keyword alignment! Make sure your best project bullets highlight real outcomes using these skills."
            if not missing
            else f"Strong fit ({match_pct}%). Consider weaving {', '.join(missing[:3])} into Skills/Projects if you have hands-on experience."
        )
    elif match_pct >= 45:
        badge_label, badge_class = "Partial Match", "brand"
        rec = f"Good overlap. To boost ATS score for this role, review missing keywords ({', '.join(missing[:4])}) and reflect any you know in Step 4."
    else:
        badge_label, badge_class = "Low Match", "warn"
        rec = f"Only {len(matched)} of {len(jd_keywords)} JD keywords found. Tailor your Headline, Summary, and honest Skills for this role."

    return {
        "match_pct": match_pct,
        "badge_label": badge_label,
        "badge_class": badge_class,
        "matched_keywords": matched,
        "missing_keywords": missing,
        "total_keywords": len(jd_keywords),
        "headline_aligned": headline_aligned,
        "recommendation": rec,
    }


def build_job_presets(domain_name: str = "") -> list[dict[str, str]]:
    """Return quick one-click Job Matcher presets tailored to the user's top domain."""
    presets = []
    normalized = (domain_name or "").strip()
    if normalized and normalized.lower() in DOMAIN_SKILL_SUGGESTIONS:
        skills_csv = ", ".join(DOMAIN_SKILL_SUGGESTIONS[normalized.lower()])
        presets.append({
            "label": normalized,
            "title": f"Junior {normalized} Role",
            "description": f"Looking for a candidate in {normalized} with hands-on skills in {skills_csv}, strong fundamentals, and project experience.",
        })

    defaults = [
        {
            "label": "Web Developer",
            "title": "Junior Web Developer",
            "description": "Seeking a Junior Web Developer proficient in HTML5, CSS3, JavaScript, Django, React, REST APIs, PostgreSQL, and Git.",
        },
        {
            "label": "Data Analyst",
            "title": "Data Analyst Intern",
            "description": "Looking for a Data Analyst Intern skilled in Python, SQL, Pandas, Excel, Power BI, Statistics, and Data Cleaning.",
        },
        {
            "label": "Cloud / DevOps",
            "title": "Associate Cloud & DevOps Engineer",
            "description": "Seeking a Cloud & DevOps associate familiar with AWS, Linux, Docker, Kubernetes, CI/CD, GitHub Actions, Terraform, and Monitoring.",
        },
    ]
    seen_labels = {p["label"].lower() for p in presets}
    for d in defaults:
        if d["label"].lower() not in seen_labels and len(presets) < 4:
            presets.append(d)
    return presets
