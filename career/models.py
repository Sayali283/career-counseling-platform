from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class CustomUser(AbstractUser):
    full_name = models.CharField(max_length=255)
    profile_picture = models.ImageField(
        upload_to="profile_pics/",
        default="",
        blank=True,
        null=True,
    )
    tenth_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    twelfth_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    graduation_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    graduation_year = models.IntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1950), MaxValueValidator(2100)],
    )
    graduation_stream = models.CharField(max_length=100, null=True, blank=True)
    resume = models.FileField(upload_to="resumes/", blank=True, null=True)
    email = models.EmailField(unique=True)
    date_joined = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return self.username

    @property
    def has_profile_picture(self) -> bool:
        """Return True only when a user-uploaded profile image path exists."""
        return bool(
            self.profile_picture
            and self.profile_picture.name
            and self.profile_picture.name != "profile_pics/default-avatar.jpg"
        )


class UserProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE)
    phone = models.CharField(max_length=20, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    other_graduation_stream = models.CharField(max_length=100, blank=True, null=True)

    def is_complete(self):
        required_fields = [
            self.user.full_name,
            self.user.email,
            self.user.tenth_percentage,
            self.user.twelfth_percentage,
            self.user.graduation_percentage,
            self.user.graduation_year,
            self.user.graduation_stream,
            self.user.resume,
        ]
        return all(required_fields)

    def __str__(self):
        return f"Profile for {self.user.username}"


class InterestQuestion(models.Model):
    question_no = models.CharField(max_length=10, unique=True)
    question_text = models.TextField()

    class Meta:
        db_table = "interest_questions"

    def __str__(self):
        return f"{self.question_no}: {self.question_text[:50]}"


class InterestOption(models.Model):
    option_label = models.CharField(max_length=1)
    option_text = models.TextField()
    question = models.ForeignKey(InterestQuestion, related_name="options", on_delete=models.CASCADE)
    domain = models.ForeignKey("Domain", on_delete=models.CASCADE, null=True)

    class Meta:
        db_table = "interest_options"

    def __str__(self):
        return f"{self.question.question_no} {self.option_label}"


class InterestResult(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="interest_results",
    )
    recommended_domains = models.JSONField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"Interest result for {self.user.username} - {self.timestamp}"


class Roadmap(models.Model):
    LEVEL_CHOICES = [
        ("beginner", "Beginner"),
        ("intermediate", "Intermediate"),
        ("expert", "Expert"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="roadmaps",
    )
    domain = models.ForeignKey("Domain", on_delete=models.CASCADE)
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES)
    generated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("user", "domain")
        ordering = ["-generated_at"]

    def __str__(self):
        return f"{self.user.username} - {self.domain.DomainName} ({self.level})"


class RoadmapMilestone(models.Model):
    domain = models.ForeignKey("Domain", on_delete=models.CASCADE, related_name="milestones")
    level = models.CharField(max_length=20, choices=Roadmap.LEVEL_CHOICES)
    order = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    summary = models.TextField()
    details_html = models.TextField()

    class Meta:
        unique_together = ("domain", "level", "order")
        ordering = ["domain", "level", "order"]

    def __str__(self):
        return f"{self.domain.DomainName} [{self.level}] #{self.order}: {self.title}"


class RoadmapStepProgress(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="roadmap_step_progress",
    )
    milestone = models.ForeignKey(
        RoadmapMilestone,
        on_delete=models.CASCADE,
        related_name="user_completions",
    )
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "milestone")

    def __str__(self):
        return f"{self.user.username} completed {self.milestone}"


class Course(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField()
    domain = models.CharField(max_length=100)
    link = models.URLField()
    image = models.URLField(blank=True, null=True)

    def __str__(self):
        return self.title


class Progress(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    profile_complete = models.BooleanField(default=False)
    test_complete = models.BooleanField(default=False)
    roadmap_complete = models.BooleanField(default=False)
    courses_complete = models.BooleanField(default=False)
    domain_complete = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username}'s Progress"


class Domain(models.Model):
    DomainID = models.AutoField(primary_key=True)
    DomainName = models.CharField(max_length=255)

    class Meta:
        db_table = "domains"

    def __str__(self):
        return self.DomainName


class DomainQuestion(models.Model):
    Domain = models.ForeignKey(Domain, on_delete=models.CASCADE, related_name="questions")
    DomainQuestionID = models.AutoField(primary_key=True)
    QuestionNumber = models.IntegerField()
    QuestionText = models.TextField(null=True, blank=True)
    OptionA = models.TextField(null=True, blank=True)
    OptionB = models.TextField(null=True, blank=True)
    OptionC = models.TextField(null=True, blank=True)
    OptionD = models.TextField(null=True, blank=True)
    CorrectAnswer = models.CharField(max_length=1, null=True, blank=True)
    Explanation = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "domainquestions"
        unique_together = ("Domain", "QuestionNumber")

    def __str__(self):
        return f"{self.Domain.DomainName} Q{self.QuestionNumber}"


class DomainTestResult(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    domain = models.ForeignKey(Domain, on_delete=models.CASCADE)
    score = models.IntegerField()
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.user.username} - {self.domain.DomainName} - {self.score}"


class StoredMedia(models.Model):
    """Database-backed media blob for stateless serverless deployments."""

    name = models.CharField(max_length=500, unique=True)
    content = models.BinaryField()
    content_type = models.CharField(max_length=150, default="application/octet-stream")
    size = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.name} ({self.size} bytes)"
