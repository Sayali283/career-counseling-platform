from django.contrib import admin

from .models import Education, Resume, WorkExperience


class EducationInline(admin.TabularInline):
    model = Education
    extra = 0


class WorkExperienceInline(admin.TabularInline):
    model = WorkExperience
    extra = 0


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ("id", "full_name", "user", "template", "updated_at")
    list_filter = ("template",)
    search_fields = ("full_name", "email", "user__username")
    inlines = (EducationInline, WorkExperienceInline)
