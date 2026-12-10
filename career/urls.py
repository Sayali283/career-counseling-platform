from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views

urlpatterns = [
    path("", views.landing_view, name="home"),
    path("login/", views.login_view, name="login"),
    path("accounts/login/", views.login_view, name="account_login"),
    path(
        "accounts/password/reset/",
        auth_views.PasswordResetView.as_view(
            template_name="registration/password_reset_form.html"
        ),
        name="password_reset",
    ),
    path(
        "accounts/password/reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="registration/password_reset_done.html"
        ),
        name="password_reset_done",
    ),
    path(
        "accounts/reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="registration/password_reset_confirm.html"
        ),
        name="password_reset_confirm",
    ),
    path(
        "accounts/reset/done/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="registration/password_reset_complete.html"
        ),
        name="password_reset_complete",
    ),
    path("signup/", views.signup_view, name="signup"),
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("profile/", views.profile_view, name="profile"),
    path("assessment/", views.assessment_view, name="assessment"),
    path("domains/", views.domain_list_view, name="domain_list"),
    path("domain-tests/<int:domain_id>/", views.start_test, name="start_test"),
    path("submit_test/<int:domain_id>/", views.submit_test, name="submit_test"),
    path("domain-result/<int:domain_id>/", views.domain_result_view, name="domain_result"),
    path("domain-history/", views.domain_result_history_view, name="domain_result_history"),
    path("interest_questions/", views.interest_questions_view, name="interest_questions"),
    path("save-answer/", views.save_interest_answer, name="save_interest_answer"),
    path("submit-test/", views.submit_interest_test, name="submit_interest_test"),
    path("interest-result/", views.interest_result_view, name="interest_result"),
    path("generate-roadmap/<int:domain_id>/", views.roadmap_view, name="generate_roadmap"),
    path("roadmap/", views.roadmap_view, name="roadmap"),
    path("roadmap/milestone/<int:milestone_id>/toggle/", views.toggle_roadmap_milestone, name="toggle_roadmap_milestone"),
    path("courses/", views.courses_view, name="courses"),
    path("search_courses/", views.search_courses, name="search_courses"),
    path("progress/", views.progress_view, name="progress"),
    path("update-progress/", views.update_progress_view, name="update_progress"),
    path("reset-progress/", views.reset_progress_view, name="reset_progress"),
    path("terms/", views.terms_view, name="terms"),
    path("logout/", views.logout_view, name="logout"),
    path("jobs/", views.jobs_page_view, name="jobs_page"),
    path("api/jobs/", views.jobs_api_view, name="jobs_api"),
    # Let allauth handle remaining /accounts/ endpoints (social auth, etc.)
    path("accounts/", include("allauth.urls")),
]
