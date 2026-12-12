from django.urls import path

from . import views

app_name = "resume_builder"

urlpatterns = [
    path("", views.resume_list, name="resume_home"),
    path("create/", views.create_resume, name="resume_create"),
    path("edit/<int:resume_id>/personal/", views.edit_personal, name="resume_edit_personal"),
    path("create/<int:resume_id>/education/", views.resume_education, name="resume_education"),
    path("create/<int:resume_id>/experience/", views.resume_experience, name="resume_experience"),
    path("create/<int:resume_id>/skills/", views.resume_skills, name="resume_skills"),
    path("change-template/<int:pk>/", views.change_template, name="change_template"),
    path("ats-match/<int:pk>/", views.ats_match, name="ats_match"),
    path("list/", views.resume_list, name="resume_list"),
    path("view/<int:pk>/", views.resume_view, name="resume_view"),
    path("download/<int:pk>/", views.download_resume_pdf, name="resume_download"),
    path("edit/<int:pk>/", views.edit_resume, name="resume_edit"),
    path("delete/<int:pk>/", views.delete_resume, name="resume_delete"),
]
