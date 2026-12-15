import json
from collections import Counter
from io import BytesIO
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from career.models import (
    Course,
    CustomUser,
    Domain,
    DomainQuestion,
    DomainTestResult,
    InterestOption,
    InterestQuestion,
    InterestResult,
    Progress,
    Roadmap,
    RoadmapMilestone,
    RoadmapStepProgress,
    StoredMedia,
    UserProfile,
)


def _valid_png_bytes():
    buf = BytesIO()
    Image.new("RGB", (20, 20), color="blue").save(buf, format="PNG")
    return buf.getvalue()


@override_settings(
    SECURE_SSL_REDIRECT=False,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class HealthAndAuthTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = CustomUser.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPassword!123",
            full_name="Alice Example",
        )

    def tearDown(self):
        cache.clear()

    def test_health_check(self):
        res = self.client.get(reverse("health_check"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok", "database": "connected"})

    def test_robots_and_favicon(self):
        robots = self.client.get(reverse("robots_txt"))
        self.assertEqual(robots.status_code, 200)
        self.assertIn(b"Disallow: /admin/", robots.content)

        favicon = self.client.get(reverse("favicon"))
        self.assertEqual(favicon.status_code, 301)
        self.assertTrue(favicon["Location"].endswith("/static/favicon.ico"))

    def test_signup_creates_profile_and_progress(self):
        page = self.client.get(reverse("signup"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'name="full_name"')
        self.assertContains(page, 'name="username"')
        self.assertContains(page, 'name="email"')

        invalid = self.client.post(
            reverse("signup"),
            {
                "username": "missingname",
                "email": "missingname@example.com",
                "password1": "ValidPass!99",
                "password2": "ValidPass!99",
            },
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertContains(invalid, "This field is required.")

        res = self.client.post(
            reverse("signup"),
            {
                "username": "bob",
                "email": "BOB@Example.com",
                "full_name": "Bob Builder",
                "password1": "ValidPass!99",
                "password2": "ValidPass!99",
            },
        )
        self.assertRedirects(res, reverse("dashboard"))
        user = CustomUser.objects.get(username="bob")
        self.assertEqual(user.email, "bob@example.com")
        self.assertTrue(UserProfile.objects.filter(user=user).exists())
        self.assertTrue(Progress.objects.filter(user=user).exists())

    def test_signup_honeypot_and_rate_limit(self):
        # Honeypot filled -> blocked with 400
        bot_res = self.client.post(
            reverse("signup"),
            {
                "username": "botuser",
                "email": "bot@example.com",
                "full_name": "Bot User",
                "password1": "ValidPass!99",
                "password2": "ValidPass!99",
                "website": "https://spam.example",
            },
        )
        self.assertEqual(bot_res.status_code, 400)
        self.assertFalse(CustomUser.objects.filter(username="botuser").exists())

        # Rate limit after 5 attempts
        for i in range(5):
            self.client.post(
                reverse("signup"),
                {"username": f"u{i}", "email": f"u{i}@x.com", "full_name": "Bad"},
            )
        limited = self.client.post(
            reverse("signup"),
            {"username": "u6", "email": "u6@x.com", "full_name": "Bad"},
        )
        self.assertEqual(limited.status_code, 429)

    def test_login_by_username_email_and_rate_limit(self):
        res = self.client.post(
            reverse("login"),
            {"username": "alice@example.com", "password": "StrongPassword!123"},
        )
        self.assertRedirects(res, reverse("dashboard"))
        self.client.post(reverse("logout"))

        res2 = self.client.post(
            reverse("login"),
            {"username": "alice", "password": "StrongPassword!123"},
        )
        self.assertRedirects(res2, reverse("dashboard"))
        self.client.post(reverse("logout"))

        for _ in range(10):
            self.client.post(reverse("login"), {"username": "alice", "password": "wrong"})
        blocked = self.client.post(reverse("login"), {"username": "alice", "password": "wrong"})
        self.assertEqual(blocked.status_code, 429)

    def test_login_blocks_open_redirect(self):
        res = self.client.post(
            f"{reverse('login')}?next=https://evil.example/phish",
            {"username": "alice", "password": "StrongPassword!123"},
        )
        self.assertRedirects(res, reverse("dashboard"))

    def test_terms_and_logout_get_page(self):
        res = self.client.get(reverse("terms"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Terms and Conditions")
        self.assertContains(res, "terms_and_conditions.pdf")

        signup_page = self.client.get(reverse("signup"))
        self.assertEqual(signup_page.status_code, 200)
        self.assertContains(signup_page, reverse("terms"))

        self.client.force_login(self.user)
        logout_page = self.client.get(reverse("logout"))
        self.assertEqual(logout_page.status_code, 200)
        self.assertIn("_auth_user_id", self.client.session)


@override_settings(SECURE_SSL_REDIRECT=False)
class ProfileAndAssessmentFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = CustomUser.objects.create_user(
            username="student1",
            email="student1@example.com",
            password="StrongPassword!123",
            full_name="Student One",
        )
        self.client.force_login(self.user)

        self.domains = []
        for i in range(1, 26):
            name = "AI & ML" if i == 4 else f"Domain {i}"
            if i == 1:
                name = "Software Developer"
            elif i == 2:
                name = "Web Development"
            self.domains.append(Domain.objects.create(DomainID=i, DomainName=name))

        for q_idx in range(1, 26):
            q = InterestQuestion.objects.create(
                question_no=f"Q{q_idx}",
                question_text=f"Question {q_idx}",
            )
            InterestOption.objects.create(
                question=q, option_label="A", option_text="Opt A", domain=self.domains[q_idx - 1]
            )
            InterestOption.objects.create(
                question=q, option_label="B", option_text="Opt B", domain=self.domains[3]
            )
            InterestOption.objects.create(
                question=q, option_label="C", option_text="Opt C", domain=self.domains[0]
            )
            InterestOption.objects.create(
                question=q, option_label="D", option_text="Opt D", domain=self.domains[1]
            )

    def tearDown(self):
        cache.clear()

    def test_profile_update_validates_files_images_and_prevents_email_tamper(self):
        bad_file = SimpleUploadedFile("hack.exe", b"MZ", content_type="application/octet-stream")
        fake_img = SimpleUploadedFile("fake.png", b"not-a-real-png", content_type="image/png")
        res = self.client.post(
            reverse("profile"),
            {
                "full_name": "Student One Updated",
                "email": "attacker@example.com",
                "tenth_percentage": "88.50",
                "twelfth_percentage": "91.00",
                "graduation_percentage": "84.00",
                "graduation_year": "2025",
                "graduation_stream": "BTech Computer Science",
                "profile_picture": fake_img,
                "resume": bad_file,
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("profile_picture", res.context["form"].errors)
        self.assertIn("resume", res.context["form"].errors)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "student1@example.com")

        good_img = SimpleUploadedFile("avatar.png", _valid_png_bytes(), content_type="image/png")
        good_pdf = SimpleUploadedFile("resume.pdf", b"%PDF-1.4\n%", content_type="application/pdf")
        res2 = self.client.post(
            reverse("profile"),
            {
                "full_name": "Student One Updated",
                "tenth_percentage": "88.50",
                "twelfth_percentage": "91.00",
                "graduation_percentage": "84.00",
                "graduation_year": "2025",
                "graduation_stream": "BTech Computer Science",
                "profile_picture": good_img,
                "resume": good_pdf,
            },
        )
        self.assertRedirects(res2, reverse("profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Student One Updated")
        self.assertTrue(Progress.objects.get(user=self.user).profile_complete)

    def test_domain_list_and_dashboard_routes(self):
        dash = self.client.get(reverse("dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, reverse("domain_list"))
        self.assertContains(dash, 'id="mobileQuickDrawer"')
        self.assertContains(dash, 'class="pm-lbl-short"')

        prof = self.client.get(reverse("profile"))
        self.assertEqual(prof.status_code, 200)
        self.assertContains(prof, 'class="res res-profile"')

        dom_list = self.client.get(reverse("domain_list"))
        self.assertEqual(dom_list.status_code, 200)

    def test_interest_test_requires_csrf_and_supports_retake_history(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)

        answers_b = {str(q.id): "B" for q in InterestQuestion.objects.all()}
        no_csrf = csrf_client.post(
            reverse("submit_interest_test"),
            data=json.dumps({"answers": answers_b}),
            content_type="application/json",
        )
        self.assertEqual(no_csrf.status_code, 403)

        res = self.client.post(
            reverse("submit_interest_test"),
            data=json.dumps({"answers": answers_b}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(InterestResult.objects.filter(user=self.user).count(), 1)
        self.assertEqual(InterestResult.objects.first().recommended_domains[0], 4)
        self.assertTrue(Progress.objects.get(user=self.user).test_complete)

        # Retake with Option C -> Software Developer (1)
        answers_c = {str(q.id): "C" for q in InterestQuestion.objects.all()}
        retake = self.client.post(
            reverse("submit_interest_test"),
            data=json.dumps({"answers": answers_c}),
            content_type="application/json",
        )
        self.assertEqual(retake.status_code, 200)
        self.assertEqual(InterestResult.objects.filter(user=self.user).count(), 2)
        result_page = self.client.get(reverse("interest_result"))
        self.assertEqual(result_page.status_code, 200)
        self.assertContains(result_page, "Software Developer")

    def test_domain_test_history_multi_roadmaps_and_milestone_toggle(self):
        ai_domain = self.domains[3]
        web_domain = self.domains[1]

        # Seed DB milestones for AI & ML intermediate/expert
        m1 = RoadmapMilestone.objects.create(
            domain=ai_domain,
            level="intermediate",
            order=1,
            title="Core Concepts",
            summary="Neural Networks and Evaluation",
            details_html="<p>Study deep learning fundamentals.</p>",
        )
        RoadmapMilestone.objects.create(
            domain=ai_domain,
            level="expert",
            order=1,
            title="Expert Scaling",
            summary="Distributed training",
            details_html="<p>Scale models in production.</p>",
        )

        # Empty domain redirects safely
        empty_res = self.client.get(reverse("start_test", args=[1]))
        self.assertRedirects(empty_res, reverse("domain_list"))

        questions = [
            DomainQuestion.objects.create(
                Domain=ai_domain,
                QuestionNumber=idx,
                QuestionText=f"Q{idx}",
                OptionA="A",
                OptionB="B",
                OptionC="C",
                OptionD="D",
                CorrectAnswer="A",
                Explanation="Because A.",
            )
            for idx in range(1, 6)
        ]

        # Attempt 1: 4/5 -> 80%
        self.client.get(reverse("start_test", args=[ai_domain.DomainID]))
        payload = {str(q.DomainQuestionID): ("A" if i < 4 else "B") for i, q in enumerate(questions)}
        sub_res = self.client.post(
            reverse("submit_test", args=[ai_domain.DomainID]),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(sub_res.status_code, 200)

        # Attempt 2: 5/5 -> 100% (history keeps BOTH attempts)
        self.client.get(reverse("start_test", args=[ai_domain.DomainID]))
        payload2 = {str(q.DomainQuestionID): "A" for q in questions}
        self.client.post(
            reverse("submit_test", args=[ai_domain.DomainID]),
            data=json.dumps(payload2),
            content_type="application/json",
        )
        self.assertEqual(DomainTestResult.objects.filter(user=self.user, domain=ai_domain).count(), 2)
        self.assertTrue(Progress.objects.get(user=self.user).domain_complete)

        # Generate AI & ML roadmap (intermediate since 10th/12th unset)
        rm_res = self.client.get(reverse("generate_roadmap", args=[ai_domain.DomainID]))
        self.assertEqual(rm_res.status_code, 200)
        self.assertContains(rm_res, "Core Concepts")

        # Toggle milestone completion
        tog = self.client.post(reverse("toggle_roadmap_milestone", args=[m1.id]))
        self.assertEqual(tog.status_code, 200)
        self.assertTrue(tog.json()["completed"])
        self.assertEqual(tog.json()["completed_count"], 1)
        self.assertTrue(RoadmapStepProgress.objects.filter(user=self.user, milestone=m1).exists())

        # Second domain test + roadmap does NOT overwrite first domain roadmap
        web_q = DomainQuestion.objects.create(
            Domain=web_domain,
            QuestionNumber=1,
            QuestionText="Web Q1",
            OptionA="A",
            OptionB="B",
            OptionC="C",
            OptionD="D",
            CorrectAnswer="A",
        )
        self.client.get(reverse("start_test", args=[web_domain.DomainID]))
        self.client.post(
            reverse("submit_test", args=[web_domain.DomainID]),
            data=json.dumps({str(web_q.DomainQuestionID): "A"}),
            content_type="application/json",
        )
        self.client.get(reverse("generate_roadmap", args=[web_domain.DomainID]))
        self.assertEqual(Roadmap.objects.filter(user=self.user).count(), 2)

    def test_courses_search_queries_database(self):
        Course.objects.create(
            title="Elements of AI",
            description="Intro AI course",
            domain="AI & ML",
            link="https://www.elementsofai.com/",
        )
        Course.objects.create(
            title="SQLBolt",
            description="Learn SQL",
            domain="DBMS",
            link="https://sqlbolt.com/",
        )

        res = self.client.get(reverse("search_courses"), {"q": "AI", "domain": "ai-ml"})
        self.assertEqual(res.status_code, 200)
        courses = res.json()["courses"]
        self.assertEqual(len(courses), 1)
        self.assertEqual(courses[0]["title"], "Elements of AI")

    @patch.dict("os.environ", {"SERPAPI_API_KEY": ""})
    def test_jobs_api_requires_api_key(self):
        res = self.client.get(reverse("jobs_api"), {"domains": "AI & ML"})
        self.assertEqual(res.status_code, 503)

    @patch.dict("os.environ", {"SERPAPI_API_KEY": "test-key"})
    @patch("career.views.requests.get")
    def test_jobs_api_caches_results_and_rate_limits(self, mock_get):
        mock_resp = Mock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "jobs_results": [{"title": "ML Engineer", "company_name": "Acme", "location": "India"}]
        }
        mock_get.return_value = mock_resp

        # First call hits SerpApi; second identical call hits cache
        res1 = self.client.get(
            reverse("jobs_api"),
            {"domains": "AI & ML", "location": "Bengaluru", "employment_type": "INTERN"},
        )
        res2 = self.client.get(
            reverse("jobs_api"),
            {"domains": "AI & ML", "location": "Bengaluru", "employment_type": "INTERN"},
        )
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(mock_get.call_count, 1)

        # Exhaust remaining 28 allowed calls, 31st returns 429
        for _ in range(28):
            self.client.get(reverse("jobs_api"), {"domains": "AI & ML"})
        limited = self.client.get(reverse("jobs_api"), {"domains": "AI & ML"})
        self.assertEqual(limited.status_code, 429)

    def test_progress_update_and_reset(self):
        res = self.client.post(
            reverse("update_progress"),
            data=json.dumps({"task": "courses"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(Progress.objects.get(user=self.user).courses_complete)

        res2 = self.client.post(reverse("reset_progress"))
        self.assertEqual(res2.status_code, 200)
        self.assertFalse(Progress.objects.get(user=self.user).courses_complete)


@override_settings(SECURE_SSL_REDIRECT=False)
class SeedDataTests(TestCase):
    def test_seed_data_is_idempotent_and_balanced(self):
        call_command("seed_data")
        self.assertEqual(Domain.objects.count(), 25)
        self.assertEqual(DomainQuestion.objects.count(), 3750)
        self.assertEqual(InterestQuestion.objects.count(), 25)
        self.assertEqual(InterestOption.objects.count(), 100)
        self.assertEqual(Course.objects.count(), 124)
        self.assertEqual(RoadmapMilestone.objects.count(), 593)

        domain_counts = Counter(InterestOption.objects.values_list("domain_id", flat=True))
        self.assertEqual(len(domain_counts), 25)
        self.assertEqual(set(domain_counts.values()), {4})

        # Running a second time must not duplicate records
        call_command("seed_data")
        self.assertEqual(Domain.objects.count(), 25)
        self.assertEqual(RoadmapMilestone.objects.count(), 593)


@override_settings(SECURE_SSL_REDIRECT=False)
class RuntimeHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = CustomUser.objects.create_user(
            username="csrfcheckuser",
            email="csrfcheck@example.com",
            password="StrongPass987!",
        )

    def test_landing_page_renders_for_anonymous_and_authenticated(self):
        from django.contrib.auth import get_user_model

        anon = self.client.get(reverse("home"))
        self.assertEqual(anon.status_code, 200)
        self.assertTemplateUsed(anon, "landing.html")
        self.assertIn("no-store", anon.get("Cache-Control", ""))
        self.assertContains(anon, "Don't guess your career.")
        self.assertContains(anon, "Questions students ask")
        self.assertContains(anon, 'class="landing-bottom-nav"')
        self.assertContains(anon, reverse("signup"))
        self.assertContains(anon, reverse("login"))

        User = get_user_model()
        user = User.objects.create_user(
            username="landingtester",
            email="landingtester@example.com",
            password="StrongPassword123!",
            full_name="Landing Tester",
        )
        self.client.force_login(user)
        auth = self.client.get(reverse("home"))
        self.assertEqual(auth.status_code, 200)
        self.assertContains(auth, reverse("dashboard"))
        self.assertContains(auth, "Open your dashboard")

    def test_auth_pages_disable_caching(self):
        for route in (reverse("home"), reverse("login"), reverse("signup")):
            res = self.client.get(route)
            self.assertEqual(res.status_code, 200)
            self.assertIn("no-store", res.get("Cache-Control", ""))

    def test_csrf_failure_renders_themed_recovery_page(self):
        csrf_client = Client(enforce_csrf_checks=True)
        # Unauthenticated stale token renders Reload Login Page
        anon_res = csrf_client.post(
            reverse("login"),
            {"username": "csrfcheckuser", "password": "StrongPass987!", "csrfmiddlewaretoken": "stale"},
        )
        self.assertEqual(anon_res.status_code, 403)
        self.assertContains(anon_res, "Security Token Expired", status_code=403)
        self.assertContains(anon_res, reverse("login"), status_code=403)

        # Authenticated user whose second submit carries a pre-login token sees Go to Dashboard
        csrf_client.get(reverse("login"))
        old_token = csrf_client.cookies["csrftoken"].value
        ok = csrf_client.post(
            reverse("login"),
            {"username": "csrfcheckuser", "password": "StrongPass987!", "csrfmiddlewaretoken": old_token},
        )
        self.assertEqual(ok.status_code, 302)

        stale_res = csrf_client.post(
            reverse("login"),
            {"username": "csrfcheckuser", "password": "StrongPass987!", "csrfmiddlewaretoken": old_token},
        )
        self.assertEqual(stale_res.status_code, 403)
        self.assertContains(stale_res, "Security Token Expired", status_code=403)
        self.assertContains(stale_res, reverse("dashboard"), status_code=403)

    def test_resume_root_route_resolves(self):
        self.client.force_login(self.user)
        res = self.client.get("/resume/")
        self.assertEqual(res.status_code, 200)

    @patch.dict("os.environ", {"SERPAPI_API_KEY": "super-secret-serp-key"})
    @patch("career.views.requests.get")
    def test_jobs_api_redacts_api_key_in_error_logs(self, mock_get):
        import requests as req_lib

        mock_get.side_effect = req_lib.ConnectionError(
            "Failed connecting to https://serpapi.com/search.json?api_key=super-secret-serp-key&q=dev"
        )
        self.client.force_login(self.user)
        with self.assertLogs("career.views", level="WARNING") as captured:
            res = self.client.get(reverse("jobs_api"), {"domains": "Web Development"})
        self.assertEqual(res.status_code, 502)
        joined = "\n".join(captured.output)
        self.assertNotIn("super-secret-serp-key", joined)
        self.assertIn("api_key=REDACTED", joined)

    def test_database_config_from_url_supports_postgres_and_mysql(self):
        from career_counseling.settings import _database_config_from_url

        pg = _database_config_from_url(
            "postgres://pguser:s3cr3t@ep-cool-db.us-east-1.aws.neon.tech:5432/neondb?pgbouncer=true&sslmode=require",
            conn_max_age=0,
        )
        self.assertEqual(pg["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(pg["NAME"], "neondb")
        self.assertEqual(pg["USER"], "pguser")
        self.assertEqual(pg["PASSWORD"], "s3cr3t")
        self.assertEqual(pg["HOST"], "ep-cool-db.us-east-1.aws.neon.tech")
        self.assertEqual(pg["PORT"], "5432")
        self.assertEqual(pg["CONN_MAX_AGE"], 0)
        self.assertTrue(pg["CONN_HEALTH_CHECKS"])
        self.assertEqual(pg["OPTIONS"], {"sslmode": "require"})

        pg_default_ssl = _database_config_from_url("postgresql://u:p@db.supabase.co/postgres", 30)
        self.assertEqual(pg_default_ssl["OPTIONS"], {"sslmode": "require"})

        my = _database_config_from_url("mysql://myuser:pass@mysql.example.com:3306/careerdb", 60)
        self.assertEqual(my["ENGINE"], "django.db.backends.mysql")
        self.assertEqual(my["NAME"], "careerdb")
        self.assertEqual(my["OPTIONS"], {"charset": "utf8mb4"})

    def test_google_oauth_populates_full_name_and_auto_connects_verified_email(self):
        from allauth.core.context import request_context
        from allauth.socialaccount.adapter import get_adapter
        from allauth.socialaccount.helpers import complete_social_login
        from django.contrib.auth.models import AnonymousUser
        from django.contrib.messages.middleware import MessageMiddleware
        from django.contrib.sessions.middleware import SessionMiddleware
        from django.test import RequestFactory

        def make_req():
            req = RequestFactory().get("/accounts/google/login/callback/")
            req.user = AnonymousUser()
            SessionMiddleware(lambda r: None).process_request(req)
            MessageMiddleware(lambda r: None).process_request(req)
            return req

        req1 = make_req()
        with request_context(req1):
            provider = get_adapter().get_provider(req1, "google")
            sl_new = provider.sociallogin_from_response(
                req1,
                {
                    "id": "google-new-1",
                    "email": "freshgoogleuser@gmail.com",
                    "verified_email": True,
                    "name": "Fresh Google User",
                    "given_name": "Fresh",
                    "family_name": "User",
                },
            )
            res_new = complete_social_login(req1, sl_new)
        self.assertEqual(res_new.status_code, 302)
        self.assertEqual(res_new["Location"], reverse("dashboard"))
        created = CustomUser.objects.get(email="freshgoogleuser@gmail.com")
        self.assertEqual(created.full_name, "Fresh Google User")

        existing = CustomUser.objects.create_user(
            username="existinggoogle",
            email="existinggoogle@gmail.com",
            password="StrongPassword!123",
            full_name="Existing Google",
        )
        req2 = make_req()
        with request_context(req2):
            provider2 = get_adapter().get_provider(req2, "google")
            sl_dup = provider2.sociallogin_from_response(
                req2,
                {
                    "id": "google-dup-2",
                    "email": "existinggoogle@gmail.com",
                    "verified_email": True,
                    "name": "Existing Google",
                },
            )
            res_dup = complete_social_login(req2, sl_dup)
        self.assertEqual(res_dup.status_code, 302)
        self.assertEqual(res_dup["Location"], reverse("dashboard"))
        self.assertTrue(existing.socialaccount_set.filter(provider="google").exists())


def _large_png_bytes(width=1000, height=800):
    buf = BytesIO()
    Image.new("RGB", (width, height), color="teal").save(buf, format="PNG")
    return buf.getvalue()


@override_settings(
    SECURE_SSL_REDIRECT=False,
    USE_DB_MEDIA=True,
    STORAGES={
        "default": {"BACKEND": "career.storage.DatabaseMediaStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
class MediaUploadAndServingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = CustomUser.objects.create_user(
            username="uploadstudent",
            email="uploadstudent@example.com",
            password="StrongPassword!123",
            full_name="Upload Student",
        )
        UserProfile.objects.get_or_create(user=self.user)
        self.other_user = CustomUser.objects.create_user(
            username="otherstudent",
            email="otherstudent@example.com",
            password="StrongPassword!123",
            full_name="Other Student",
        )
        UserProfile.objects.get_or_create(user=self.other_user)
        self.client.force_login(self.user)

    def tearDown(self):
        cache.clear()

    def test_default_user_has_no_broken_default_avatar_request(self):
        self.assertEqual(self.user.profile_picture.name, "")
        self.assertFalse(self.user.has_profile_picture)

        dash = self.client.get(reverse("dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertNotContains(dash, "default-avatar.jpg")

        # Legacy rows carrying default-avatar.jpg also must not render a dead /media URL
        CustomUser.objects.filter(pk=self.user.pk).update(
            profile_picture="profile_pics/default-avatar.jpg"
        )
        self.user.refresh_from_db()
        self.assertFalse(self.user.has_profile_picture)
        prof = self.client.get(reverse("profile"))
        self.assertEqual(prof.status_code, 200)
        self.assertNotContains(prof, "default-avatar.jpg")

    def test_database_media_storage_upload_serve_replace_and_clear(self):
        large_png = SimpleUploadedFile("avatar.png", _large_png_bytes(), content_type="image/png")
        valid_pdf = SimpleUploadedFile(
            "cv.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", content_type="application/pdf"
        )
        res = self.client.post(
            reverse("profile"),
            {
                "full_name": "Upload Student",
                "profile_picture": large_png,
                "resume": valid_pdf,
            },
        )
        self.assertRedirects(res, reverse("profile"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.has_profile_picture)
        self.assertEqual(StoredMedia.objects.count(), 2)

        pic_name = self.user.profile_picture.name
        resume_name = self.user.resume.name
        pic_record = StoredMedia.objects.get(name=pic_name)
        resized = Image.open(BytesIO(bytes(pic_record.content)))
        self.assertLessEqual(resized.width, 512)
        self.assertLessEqual(resized.height, 512)

        # Owner can fetch avatar & resume via /media/
        pic_resp = self.client.get(self.user.profile_picture.url)
        self.assertEqual(pic_resp.status_code, 200)
        self.assertEqual(pic_resp["X-Content-Type-Options"], "nosniff")
        self.assertEqual(pic_resp["Content-Type"], "image/png")
        pic_resp.close()

        resume_resp = self.client.get(self.user.resume.url)
        self.assertEqual(resume_resp.status_code, 200)
        self.assertEqual(resume_resp["Content-Type"], "application/pdf")
        self.assertEqual(resume_resp["X-Content-Type-Options"], "nosniff")
        body = b"".join(resume_resp.streaming_content)
        self.assertTrue(body.startswith(b"%PDF-1.4"))
        resume_resp.close()

        # Anonymous user cannot fetch private uploaded media
        anon = Client()
        self.assertEqual(anon.get(self.user.resume.url).status_code, 302)

        # Another student cannot fetch owner's resume or profile picture (IDOR guard)
        other_client = Client()
        other_client.force_login(self.other_user)
        self.assertEqual(other_client.get(self.user.resume.url).status_code, 404)
        self.assertEqual(other_client.get(self.user.profile_picture.url).status_code, 404)

        # Path traversal attempt returns 404
        self.assertEqual(self.client.get("/media/resumes/../../settings.py").status_code, 404)

        # Replacing avatar removes stale DB blob
        jpg_buf = BytesIO()
        Image.new("RGB", (64, 64), color="orange").save(jpg_buf, format="JPEG")
        new_pic = SimpleUploadedFile("avatar2.jpg", jpg_buf.getvalue(), content_type="image/jpeg")
        res_replace = self.client.post(
            reverse("profile"),
            {"full_name": "Upload Student", "profile_picture": new_pic},
        )
        self.assertRedirects(res_replace, reverse("profile"))
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.profile_picture.name, pic_name)
        self.assertFalse(StoredMedia.objects.filter(name=pic_name).exists())
        self.assertEqual(StoredMedia.objects.count(), 2)

        # Clearing both picture and resume removes both StoredMedia rows
        res_clear = self.client.post(
            reverse("profile"),
            {
                "full_name": "Upload Student",
                "profile_picture-clear": "on",
                "resume-clear": "on",
            },
        )
        self.assertRedirects(res_clear, reverse("profile"))
        self.user.refresh_from_db()
        self.assertFalse(self.user.has_profile_picture)
        self.assertFalse(bool(self.user.resume))
        self.assertFalse(StoredMedia.objects.filter(name=resume_name).exists())
        self.assertEqual(StoredMedia.objects.count(), 0)

    def test_rejects_spoofed_magic_bytes_empty_and_oversized_uploads(self):
        spoofed_pdf = SimpleUploadedFile(
            "spoof.pdf", b"<html><script>alert(1)</script></html>", content_type="application/pdf"
        )
        empty_img = SimpleUploadedFile("empty.png", b"", content_type="image/png")
        res_bad = self.client.post(
            reverse("profile"),
            {
                "full_name": "Upload Student",
                "profile_picture": empty_img,
                "resume": spoofed_pdf,
            },
        )
        self.assertEqual(res_bad.status_code, 200)
        self.assertIn("profile_picture", res_bad.context["form"].errors)
        self.assertIn("resume", res_bad.context["form"].errors)

        spoofed_docx = SimpleUploadedFile(
            "bad.docx",
            b"not-a-zip-archive",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        oversized_img = SimpleUploadedFile(
            "huge.jpg",
            b"\xff\xd8\xff" + (b"0" * (4 * 1024 * 1024 + 10)),
            content_type="image/jpeg",
        )
        res_huge = self.client.post(
            reverse("profile"),
            {
                "full_name": "Upload Student",
                "profile_picture": oversized_img,
                "resume": spoofed_docx,
            },
        )
        self.assertEqual(res_huge.status_code, 200)
        self.assertIn("profile_picture", res_huge.context["form"].errors)
        self.assertIn("resume", res_huge.context["form"].errors)

        valid_docx = SimpleUploadedFile(
            "my_resume.docx",
            b"PK\x03\x04valid-docx-header",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        res_ok = self.client.post(
            reverse("profile"),
            {"full_name": "Upload Student", "resume": valid_docx},
        )
        self.assertRedirects(res_ok, reverse("profile"))
        self.user.refresh_from_db()
        doc_resp = self.client.get(self.user.resume.url)
        self.assertEqual(doc_resp.status_code, 200)
        self.assertIn("attachment;", doc_resp["Content-Disposition"])
        doc_resp.close()
