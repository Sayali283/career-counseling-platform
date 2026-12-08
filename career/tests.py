import json
from io import BytesIO
from unittest.mock import Mock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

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
    UserProfile,
)


@override_settings(
    SECURE_SSL_REDIRECT=False,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class HealthAndAuthTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPassword!123",
            full_name="Alice Example",
        )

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

    def test_login_by_username_and_email(self):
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

    def test_login_blocks_open_redirect(self):
        res = self.client.post(
            f"{reverse('login')}?next=https://evil.example/phish",
            {"username": "alice", "password": "StrongPassword!123"},
        )
        self.assertRedirects(res, reverse("dashboard"))

    def test_terms_and_logout_get_page(self):
        res = self.client.get(reverse("terms"))
        self.assertEqual(res.status_code, 200)

        self.client.force_login(self.user)
        logout_page = self.client.get(reverse("logout"))
        self.assertEqual(logout_page.status_code, 200)
        # GET should not log user out
        self.assertIn("_auth_user_id", self.client.session)


@override_settings(SECURE_SSL_REDIRECT=False)
class ProfileAndAssessmentFlowTests(TestCase):
    def setUp(self):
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
            # Option A points to domain q_idx; B points to AI & ML (4)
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

    def test_profile_update_validates_files_and_prevents_email_tamper(self):
        bad_file = SimpleUploadedFile("hack.exe", b"MZ", content_type="application/octet-stream")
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
                "resume": bad_file,
            },
        )
        self.assertEqual(res.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "student1@example.com")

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
                "resume": good_pdf,
            },
        )
        self.assertRedirects(res2, reverse("profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Student One Updated")
        progress = Progress.objects.get(user=self.user)
        self.assertTrue(progress.profile_complete)

    def test_domain_list_and_dashboard_routes(self):
        dash = self.client.get(reverse("dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, reverse("domain_list"))

        dom_list = self.client.get(reverse("domain_list"))
        self.assertEqual(dom_list.status_code, 200)

    def test_interest_test_requires_csrf_and_recommends_selected_domain(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)

        answers = {str(q.id): "B" for q in InterestQuestion.objects.all()}
        no_csrf = csrf_client.post(
            reverse("submit_interest_test"),
            data=json.dumps({"answers": answers}),
            content_type="application/json",
        )
        self.assertEqual(no_csrf.status_code, 403)

        res = self.client.post(
            reverse("submit_interest_test"),
            data=json.dumps({"answers": answers}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        result = InterestResult.objects.get(user=self.user)
        self.assertEqual(result.recommended_domains[0], 4)
        self.assertTrue(Progress.objects.get(user=self.user).test_complete)

        # Duplicate submission returns 403 redirect
        dup = self.client.post(
            reverse("submit_interest_test"),
            data=json.dumps({"answers": answers}),
            content_type="application/json",
        )
        self.assertEqual(dup.status_code, 403)

    def test_domain_test_grading_and_roadmap_levels(self):
        ai_domain = self.domains[3]  # DomainID=4 ("AI & ML")

        # Empty domain redirects safely
        empty_res = self.client.get(reverse("start_test", args=[1]))
        self.assertRedirects(empty_res, reverse("domain_list"))

        questions = []
        for idx in range(1, 6):
            questions.append(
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
            )

        start_res = self.client.get(reverse("start_test", args=[ai_domain.DomainID]))
        self.assertEqual(start_res.status_code, 200)

        # Answer 4/5 correctly -> 80%
        payload = {str(q.DomainQuestionID): ("A" if i < 4 else "B") for i, q in enumerate(questions)}
        sub_res = self.client.post(
            reverse("submit_test", args=[ai_domain.DomainID]),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(sub_res.status_code, 200)
        test_result = DomainTestResult.objects.get(user=self.user, domain=ai_domain)
        self.assertEqual(test_result.score, 80)
        self.assertTrue(Progress.objects.get(user=self.user).domain_complete)

        # Without 10th/12th >= 60, score 80 produces intermediate roadmap
        rm_res = self.client.get(reverse("generate_roadmap", args=[ai_domain.DomainID]))
        self.assertEqual(rm_res.status_code, 200)
        self.assertEqual(Roadmap.objects.get(user=self.user).level, "intermediate")
        self.assertTrue(Progress.objects.get(user=self.user).roadmap_complete)

        # With >=60 in 10th and 12th, score 80 produces expert roadmap
        self.user.tenth_percentage = 75
        self.user.twelfth_percentage = 80
        self.user.save()
        rm_expert = self.client.get(reverse("generate_roadmap", args=[ai_domain.DomainID]))
        self.assertEqual(rm_expert.status_code, 200)
        self.assertEqual(Roadmap.objects.get(user=self.user).level, "expert")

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
    def test_jobs_api_returns_results(self, mock_get):
        mock_resp = Mock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "jobs_results": [{"title": "ML Engineer", "company_name": "Acme", "location": "India"}]
        }
        mock_get.return_value = mock_resp

        res = self.client.get(
            reverse("jobs_api"),
            {"domains": "AI & ML", "location": "Bengaluru", "employment_type": "INTERN"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.json()), 1)
        self.assertEqual(res.json()[0]["title"], "ML Engineer")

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
    def test_seed_data_is_idempotent(self):
        call_command("seed_data")
        self.assertEqual(Domain.objects.count(), 25)
        self.assertEqual(DomainQuestion.objects.count(), 3750)
        self.assertEqual(InterestQuestion.objects.count(), 25)
        self.assertEqual(InterestOption.objects.count(), 100)
        self.assertEqual(Course.objects.count(), 124)

        # Running a second time must not duplicate records
        call_command("seed_data")
        self.assertEqual(Domain.objects.count(), 25)
        self.assertEqual(DomainQuestion.objects.count(), 3750)
        self.assertEqual(Course.objects.count(), 124)
