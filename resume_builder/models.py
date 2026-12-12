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
    email = models.EmailField()
    country_code = models.CharField(max_length=5, default='+91')
    phone = models.CharField(max_length=15)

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
