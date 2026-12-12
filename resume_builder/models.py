from urllib.parse import urlparse

from django.db import models
from django.conf import settings


class Resume(models.Model):
    TEMPLATE_CHOICES = [
        ('modern', 'Modern Blue'),
        ('professional', 'Professional Dark'),
        ('creative', 'Creative Colorful'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='built_resumes'
    )

    full_name = models.CharField(max_length=255)
    headline = models.CharField(max_length=160, blank=True, default='')
    email = models.EmailField()
    country_code = models.CharField(max_length=5, default='+91')
    phone = models.CharField(max_length=15)
    location = models.CharField(max_length=120, blank=True, default='')
    linkedin_url = models.URLField(max_length=300, blank=True, default='')
    github_url = models.URLField(max_length=300, blank=True, default='')
    portfolio_url = models.URLField(max_length=300, blank=True, default='')
    summary = models.TextField(blank=True, default='')

    template = models.CharField(
        max_length=20,
        choices=TEMPLATE_CHOICES,
        default='modern'
    )

    # Text fields
    skills = models.TextField(blank=True, null=True)
    projects = models.TextField(blank=True, null=True)
    certifications = models.TextField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def contact_items(self):
        items = []
        if self.email:
            items.append(self.email.strip())
        phone_text = f"{self.country_code or ''} {self.phone or ''}".strip()
        if phone_text:
            items.append(phone_text)
        if (self.location or '').strip():
            items.append(self.location.strip())
        return items

    def profile_links(self):
        links = []
        for label, raw in (
            ('LinkedIn', self.linkedin_url),
            ('GitHub', self.github_url),
            ('Portfolio', self.portfolio_url),
        ):
            url = (raw or '').strip()
            if not url:
                continue
            parsed = urlparse(url)
            if parsed.scheme in {'http', 'https'} and parsed.netloc:
                display = f"{parsed.netloc}{parsed.path.rstrip('/')}".removeprefix('www.')
                links.append({'label': label, 'url': url, 'display': display})
        return links

    @staticmethod
    def _split_skill_tokens(text):
        seen = set()
        tokens = []
        for part in (text or "").split(","):
            item = part.strip().lstrip("•-* ").strip()
            if item and item.lower() not in seen:
                seen.add(item.lower())
                tokens.append(item)
        return tokens

    @staticmethod
    def _parse_skill_category(line):
        if ":" not in line:
            return None, ""
        label_raw, rest = line.split(":", 1)
        label = label_raw.strip()
        if (
            1 <= len(label) <= 32
            and "," not in label
            and not label.lower().startswith(("http", "https"))
        ):
            return label, rest
        return None, ""

    @staticmethod
    def _parse_bullet_entries(raw_text):
        entries = []
        for raw_line in (raw_text or "").splitlines():
            line = raw_line.strip().lstrip("•-*").strip()
            if not line:
                continue
            title = ""
            detail = line
            for sep in (" — ", " – ", " - ", ": "):
                if sep in line:
                    head, tail = line.split(sep, 1)
                    head_clean = head.strip()
                    if head_clean and not head_clean.lower().startswith(("http://", "https://")):
                        title = head_clean
                        detail = tail.strip()
                        break
            entries.append({"title": title, "detail": detail})
        return entries

    def parsed_skill_groups(self):
        """Parse skills text into optional category groups or flat tag list."""
        groups = []
        flat_tokens = []
        flat_seen = set()

        for raw_line in (self.skills or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            label, rest = self._parse_skill_category(line)
            if label:
                items = self._split_skill_tokens(rest)
                if items:
                    groups.append({"label": label, "items": items})
                    continue
            for tok in self._split_skill_tokens(line):
                if tok.lower() not in flat_seen:
                    flat_seen.add(tok.lower())
                    flat_tokens.append(tok)

        if groups:
            if flat_tokens:
                groups.append({"label": "Other", "items": flat_tokens})
            return groups
        if flat_tokens:
            return [{"label": "", "items": flat_tokens}]
        return []

    def parsed_projects(self):
        return self._parse_bullet_entries(self.projects)

    def parsed_certifications(self):
        return self._parse_bullet_entries(self.certifications)

    def __str__(self):
        return f"{self.full_name} - Resume"


# Single source of truth for template display details
TEMPLATE_CONFIG = {
    'modern': {
        'label': 'Modern Blue',
        'preview_class': 'modern-demo',
        'description': 'Clean, professional with gradient header',
        'icon': '🎨'
    },
    'professional': {
        'label': 'Professional Dark',
        'preview_class': 'professional-demo',
        'description': 'Formal, corporate style',
        'icon': '💼'
    },
    'creative': {
        'label': 'Creative Colorful',
        'preview_class': 'creative-demo',
        'description': 'Vibrant colors for creative roles',
        'icon': '✨'
    },
}


class Education(models.Model):
    SCHOOL_LEVELS = {"secondary", "higher_secondary"}

    EDUCATION_LEVELS = [
        ('secondary', 'Secondary (10th)'),
        ('higher_secondary', 'Higher Secondary (12th)'),
        ('graduation', 'Graduation'),
        ('post_graduation', 'Post Graduation'),
        ('diploma', 'Diploma'),
        ('phd', 'PhD'),
        ('other', 'Other'),
    ]

    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name='educations')
    level = models.CharField(max_length=20, choices=EDUCATION_LEVELS)
    degree = models.CharField(max_length=255, blank=True, default="")
    institution = models.CharField(max_length=255)
    year = models.CharField(max_length=10)
    grade = models.CharField(max_length=50, blank=True)
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order']

    def format_heading(self):
        """Return a clean non-redundant heading across school and college levels."""
        detail = (self.degree or "").strip()
        level_label = self.get_level_display()

        if self.level in self.SCHOOL_LEVELS:
            lowered = detail.lower()
            redundant = (
                not detail
                or lowered in {"10th", "12th", "secondary", "higher secondary", level_label.lower()}
            )
            return level_label if redundant else f"{level_label} — {detail}"

        if detail:
            return detail
        return level_label if self.level != "other" else "Certificate"

    def __str__(self):
        return self.format_heading()


class WorkExperience(models.Model):
    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name='experiences')
    job_title = models.CharField(max_length=255)
    company = models.CharField(max_length=255)
    start_date = models.CharField(max_length=20)
    end_date = models.CharField(max_length=20)
    description = models.TextField(blank=True)
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"{self.job_title} at {self.company}"
