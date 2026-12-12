from django.test import Client, TestCase, override_settings
from django.urls import reverse

from career.models import CustomUser, Domain, DomainTestResult, UserProfile
from resume_builder.models import Education, Resume, WorkExperience


@override_settings(SECURE_SSL_REDIRECT=False)
class ResumeBuilderTests(TestCase):
    def setUp(self):
        self.owner = CustomUser.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="StrongPassword!123",
            full_name="Owner User",
        )
        self.other = CustomUser.objects.create_user(
            username="other",
            email="other@example.com",
            password="StrongPassword!123",
            full_name="Other User",
        )

    def test_full_four_step_creation_ordering_edit_and_ats_pdf(self):
        self.client.force_login(self.owner)

        # Step 1: Personal info
        res1 = self.client.post(
            reverse("resume_builder:resume_create"),
            {
                "full_name": "Owner & User",
                "email": "owner@example.com",
                "country_code": "+91",
                "phone": "9876543210",
            },
        )
        resume = Resume.objects.get(user=self.owner)
        self.assertRedirects(
            res1, reverse("resume_builder:resume_education", kwargs={"resume_id": resume.id})
        )

        # Step 2: Education formset with explicit order
        res2 = self.client.post(
            reverse("resume_builder:resume_education", kwargs={"resume_id": resume.id}),
            {
                "educations-TOTAL_FORMS": "2",
                "educations-INITIAL_FORMS": "0",
                "educations-MIN_NUM_FORMS": "0",
                "educations-MAX_NUM_FORMS": "1000",
                "educations-0-level": "secondary",
                "educations-0-degree": "10th",
                "educations-0-institution": "High School",
                "educations-0-year": "2019",
                "educations-0-grade": "92%",
                "educations-0-order": "1",
                "educations-1-level": "graduation",
                "educations-1-degree": "BTech CS",
                "educations-1-institution": "ABC Institute",
                "educations-1-year": "2025",
                "educations-1-grade": "8.9 CGPA",
                "educations-1-order": "0",
            },
        )
        self.assertRedirects(
            res2, reverse("resume_builder:resume_experience", kwargs={"resume_id": resume.id})
        )
        ordered_edus = list(Education.objects.filter(resume=resume))
        self.assertEqual(len(ordered_edus), 2)
        self.assertEqual(ordered_edus[0].degree, "BTech CS")

        # Step 3: Experience formset
        res3 = self.client.post(
            reverse("resume_builder:resume_experience", kwargs={"resume_id": resume.id}),
            {
                "experiences-TOTAL_FORMS": "1",
                "experiences-INITIAL_FORMS": "0",
                "experiences-MIN_NUM_FORMS": "0",
                "experiences-MAX_NUM_FORMS": "1000",
                "experiences-0-job_title": "Backend Intern",
                "experiences-0-company": "Tech & Co",
                "experiences-0-start_date": "01/2025",
                "experiences-0-end_date": "06/2025",
                "experiences-0-description": "Built Django APIs <fast>.",
                "experiences-0-order": "0",
            },
        )
        self.assertRedirects(
            res3, reverse("resume_builder:resume_skills", kwargs={"resume_id": resume.id})
        )
        self.assertEqual(WorkExperience.objects.filter(resume=resume).count(), 1)

        # Step 4: Skills, Projects, Certifications
        res4 = self.client.post(
            reverse("resume_builder:resume_skills", kwargs={"resume_id": resume.id}),
            {
                "skills": "Python, Django, SQL",
                "projects": "Career Platform",
                "certifications": "AWS Cloud Practitioner",
            },
        )
        self.assertRedirects(
            res4, reverse("resume_builder:resume_view", kwargs={"pk": resume.id})
        )

        # Server-side ATS PDF download
        pdf_res = self.client.get(
            reverse("resume_builder:resume_download", kwargs={"pk": resume.id})
        )
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res["Content-Type"], "application/pdf")
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

        # Edit personal info without creating duplicate
        self.client.post(
            reverse("resume_builder:resume_edit_personal", kwargs={"resume_id": resume.id}),
            {
                "full_name": "Owner Edited",
                "email": "owner@example.com",
                "country_code": "+91",
                "phone": "9876543210",
            },
        )
        resume.refresh_from_db()
        self.assertEqual(resume.full_name, "Owner Edited")
        self.assertEqual(Resume.objects.filter(user=self.owner).count(), 1)

    def test_idor_protection_prevents_other_users_accessing_resume(self):
        resume = Resume.objects.create(
            user=self.owner,
            full_name="Private Resume",
            email="owner@example.com",
            phone="9999999999",
        )
        self.client.force_login(self.other)

        self.assertEqual(
            self.client.get(reverse("resume_builder:resume_view", kwargs={"pk": resume.id})).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("resume_builder:resume_download", kwargs={"pk": resume.id})).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("resume_builder:resume_edit_personal", kwargs={"resume_id": resume.id})
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("resume_builder:change_template", kwargs={"pk": resume.id}),
                {"template": "creative"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("resume_builder:resume_delete", kwargs={"pk": resume.id})
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("resume_builder:ats_match", kwargs={"pk": resume.id}),
                {"job_description": "Looking for Python and Django"},
            ).status_code,
            404,
        )
        self.assertTrue(Resume.objects.filter(id=resume.id).exists())

    def test_change_template_requires_csrf_and_validates_choice(self):
        resume = Resume.objects.create(
            user=self.owner,
            full_name="Template Test",
            email="owner@example.com",
            phone="9999999999",
        )
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.owner)
        self.assertEqual(
            csrf_client.post(
                reverse("resume_builder:change_template", kwargs={"pk": resume.id}),
                {"template": "creative"},
            ).status_code,
            403,
        )

        self.client.force_login(self.owner)
        bad = self.client.post(
            reverse("resume_builder:change_template", kwargs={"pk": resume.id}),
            {"template": "nonexistent"},
        )
        self.assertEqual(bad.status_code, 400)

        good = self.client.post(
            reverse("resume_builder:change_template", kwargs={"pk": resume.id}),
            {"template": "creative"},
        )
        self.assertEqual(good.status_code, 200)
        resume.refresh_from_db()
        self.assertEqual(resume.template, "creative")

    def test_delete_resume_requires_post(self):
        resume = Resume.objects.create(
            user=self.owner,
            full_name="Delete Me",
            email="owner@example.com",
            phone="9999999999",
        )
        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.get(reverse("resume_builder:resume_delete", kwargs={"pk": resume.id})).status_code,
            405,
        )
        res = self.client.post(reverse("resume_builder:resume_delete", kwargs={"pk": resume.id}))
        self.assertRedirects(res, reverse("resume_builder:resume_list"))
        self.assertFalse(Resume.objects.filter(id=resume.id).exists())

    def test_education_level_adaptation_validation_formatting_and_profile_presets(self):
        self.owner.tenth_percentage = 92.50
        self.owner.twelfth_percentage = 88.00
        self.owner.graduation_percentage = 84.25
        self.owner.graduation_year = 2026
        self.owner.graduation_stream = "B.Tech CS"
        self.owner.save()

        resume = Resume.objects.create(
            user=self.owner,
            full_name="School Test",
            email="owner@example.com",
            phone="9999999999",
        )
        self.client.force_login(self.owner)

        # GET shows dynamic level metadata and Fill from Profile presets
        get_res = self.client.get(
            reverse("resume_builder:resume_education", kwargs={"resume_id": resume.id})
        )
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, "Board / Examination")
        self.assertContains(get_res, "Stream / Board")
        self.assertContains(get_res, 'id="fill-from-profile"')
        self.assertContains(get_res, "92.5%")

        # Graduation without degree fails with visible per-field error
        invalid = self.client.post(
            reverse("resume_builder:resume_education", kwargs={"resume_id": resume.id}),
            {
                "educations-TOTAL_FORMS": "1",
                "educations-INITIAL_FORMS": "0",
                "educations-MIN_NUM_FORMS": "0",
                "educations-MAX_NUM_FORMS": "1000",
                "educations-0-level": "graduation",
                "educations-0-degree": "",
                "educations-0-institution": "ABC College",
                "educations-0-year": "2026",
                "educations-0-grade": "8.5 CGPA",
                "educations-0-order": "0",
            },
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertContains(invalid, "Please enter your degree, diploma, or certificate name.")

        # 10th without degree, 12th with stream/board, and Graduation with degree succeed
        valid = self.client.post(
            reverse("resume_builder:resume_education", kwargs={"resume_id": resume.id}),
            {
                "educations-TOTAL_FORMS": "3",
                "educations-INITIAL_FORMS": "0",
                "educations-MIN_NUM_FORMS": "0",
                "educations-MAX_NUM_FORMS": "1000",
                "educations-0-level": "secondary",
                "educations-0-degree": "",
                "educations-0-institution": "St. Xavier High School",
                "educations-0-year": "2020",
                "educations-0-grade": "92.5%",
                "educations-0-order": "2",
                "educations-1-level": "higher_secondary",
                "educations-1-degree": "Science (HSC)",
                "educations-1-institution": "City Junior College",
                "educations-1-year": "2022",
                "educations-1-grade": "88%",
                "educations-1-order": "1",
                "educations-2-level": "graduation",
                "educations-2-degree": "B.Tech CS",
                "educations-2-institution": "State University",
                "educations-2-year": "2026",
                "educations-2-grade": "84.25%",
                "educations-2-order": "0",
            },
        )
        self.assertRedirects(
            valid, reverse("resume_builder:resume_experience", kwargs={"resume_id": resume.id})
        )

        # Clean formatting in preview & PDF (no "10th (Secondary (10th))" redundancy)
        view_res = self.client.get(reverse("resume_builder:resume_view", kwargs={"pk": resume.id}))
        self.assertEqual(view_res.status_code, 200)
        self.assertContains(view_res, "<b>Secondary (10th)</b>")
        self.assertContains(view_res, "<b>Higher Secondary (12th) — Science (HSC)</b>")
        self.assertContains(view_res, "<b>B.Tech CS</b>")
        self.assertNotContains(view_res, "(Secondary (10th))")

        pdf_res = self.client.get(reverse("resume_builder:resume_download", kwargs={"pk": resume.id}))
        self.assertEqual(pdf_res.status_code, 200)
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

    def test_skills_suggestions_grouping_validation_and_bullet_rendering(self):
        web_domain = Domain.objects.create(DomainName="Web Development")
        DomainTestResult.objects.create(user=self.owner, domain=web_domain, score=80)

        resume = Resume.objects.create(
            user=self.owner,
            full_name="Skill Tester",
            email="owner@example.com",
            phone="9999999999",
        )
        self.client.force_login(self.owner)

        # GET suggests skills tailored to latest tested domain
        get_res = self.client.get(
            reverse("resume_builder:resume_skills", kwargs={"resume_id": resume.id})
        )
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, "Suggested for Web Development")
        self.assertContains(get_res, 'data-skill="Django"')

        # Over-1000 char skills rejected with visible per-field validation message
        too_long = self.client.post(
            reverse("resume_builder:resume_skills", kwargs={"resume_id": resume.id}),
            {
                "skills": "Python, " * 200,
                "projects": "",
                "certifications": "",
            },
        )
        self.assertEqual(too_long.status_code, 200)
        self.assertContains(too_long, "Technical Skills must be 1000 characters or fewer")

        # Categorized skills & structured bulleted projects/certs save and render cleanly
        valid = self.client.post(
            reverse("resume_builder:resume_skills", kwargs={"resume_id": resume.id}),
            {
                "skills": "Languages: Python, SQL, Python\nFrameworks: Django",
                "projects": "• Path Mentor — Built with Django, PostgreSQL & Gemini AI\nPortfolio Site",
                "certifications": "AWS Cloud Practitioner — Cloud Foundations",
            },
        )
        self.assertRedirects(
            valid, reverse("resume_builder:resume_view", kwargs={"pk": resume.id})
        )

        view_res = self.client.get(reverse("resume_builder:resume_view", kwargs={"pk": resume.id}))
        self.assertEqual(view_res.status_code, 200)
        self.assertContains(view_res, '<span class="pm-skill-group-label">Languages:</span>')
        self.assertContains(view_res, "<span>Python</span>")
        self.assertContains(view_res, '<ul class="pm-paper-list">')
        self.assertContains(view_res, "<b>Path Mentor</b> — Built with Django, PostgreSQL &amp; Gemini AI")
        self.assertContains(view_res, "<b>AWS Cloud Practitioner</b> — Cloud Foundations")

        pdf_res = self.client.get(reverse("resume_builder:resume_download", kwargs={"pk": resume.id}))
        self.assertEqual(pdf_res.status_code, 200)
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

    def test_personal_section_headline_summary_links_validation_and_prefill(self):
        UserProfile.objects.update_or_create(
            user=self.owner,
            defaults={"phone": "+91 98765-43210", "address": "Pune, India"},
        )
        self.client.force_login(self.owner)

        # GET pre-fills personal fields from CustomUser + UserProfile
        get_res = self.client.get(reverse("resume_builder:resume_create"))
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, 'value="Owner User"')
        self.assertContains(get_res, 'value="9876543210"')
        self.assertContains(get_res, 'value="Pune, India"')

        # Invalid phone & overly long summary fail with clean per-field errors
        bad_res = self.client.post(
            reverse("resume_builder:resume_create"),
            {
                "full_name": "Owner User",
                "headline": "Backend Developer",
                "email": "owner@example.com",
                "country_code": "+91",
                "phone": "abc-123",
                "location": "Pune, India",
                "github_url": "github.com/owner",
                "summary": "x" * 605,
            },
        )
        self.assertEqual(bad_res.status_code, 200)
        self.assertContains(bad_res, "Enter a valid phone number containing 7 to 15 digits.")
        self.assertContains(bad_res, "Professional Summary must be 600 characters or fewer")

        # Valid submission normalizes phone + assumes https scheme on URLs
        good_res = self.client.post(
            reverse("resume_builder:resume_create"),
            {
                "full_name": "Owner User",
                "headline": "Aspiring Django Developer",
                "email": "owner@example.com",
                "country_code": "+91",
                "phone": "(987) 654-3210",
                "location": "Pune, India",
                "linkedin_url": "linkedin.com/in/owner",
                "github_url": "github.com/owner",
                "portfolio_url": "https://owner.dev",
                "summary": "BCA student building full-stack Django & PostgreSQL web apps.",
            },
        )
        resume = Resume.objects.get(user=self.owner, headline="Aspiring Django Developer")
        self.assertRedirects(
            good_res, reverse("resume_builder:resume_education", kwargs={"resume_id": resume.id})
        )
        self.assertEqual(resume.phone, "9876543210")
        self.assertEqual(resume.linkedin_url, "https://linkedin.com/in/owner")
        self.assertEqual(resume.github_url, "https://github.com/owner")

        view_res = self.client.get(reverse("resume_builder:resume_view", kwargs={"pk": resume.id}))
        self.assertEqual(view_res.status_code, 200)
        self.assertContains(view_res, "Aspiring Django Developer")
        self.assertContains(view_res, "Pune, India")
        self.assertContains(view_res, "Professional Summary")
        self.assertContains(view_res, "GitHub: github.com/owner")

        pdf_res = self.client.get(reverse("resume_builder:resume_download", kwargs={"pk": resume.id}))
        self.assertEqual(pdf_res.status_code, 200)
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

    def test_ats_readiness_scoring_job_matcher_security_and_aliases(self):
        from resume_builder.ats import evaluate_resume_ats

        sparse = Resume.objects.create(
            user=self.owner,
            full_name="Sparse User",
            email="sparse@example.com",
            phone="9999999999",
        )
        sparse_ats = evaluate_resume_ats(sparse)
        self.assertLess(sparse_ats["score"], 35)

        rich = Resume.objects.create(
            user=self.owner,
            full_name="Rich User",
            headline="Full-Stack Python Developer",
            email="rich@example.com",
            phone="9876543210",
            location="Pune, India",
            linkedin_url="https://linkedin.com/in/rich",
            github_url="https://github.com/rich",
            summary=(
                "Final-year CS student building scalable web applications with Python, "
                "Django, PostgreSQL, and REST APIs for fast student workflows."
            ),
            skills="Languages: Python, SQL, HTML\nFrameworks: Django, React\nTools: Git, Linux, REST",
            projects="Path Mentor — Built and deployed Django platform serving 500+ users with 40% faster queries.",
            certifications="AWS Cloud Practitioner",
        )
        Education.objects.create(
            resume=rich,
            level="graduation",
            degree="B.Tech CS",
            institution="ABC Engineering College",
            year="2026",
            grade="8.9 CGPA",
            order=0,
        )
        WorkExperience.objects.create(
            resume=rich,
            job_title="Backend Intern",
            company="TechCorp",
            start_date="01/2026",
            end_date="Present",
            description="Developed and tested 12+ Django REST endpoints.",
            order=0,
        )
        rich_ats = evaluate_resume_ats(rich)
        self.assertGreaterEqual(rich_ats["score"], 90)
        self.assertEqual(rich_ats["badge_label"], "Excellent")

        # CSRF enforced on ats_match endpoint
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.owner)
        self.assertEqual(
            csrf_client.post(
                reverse("resume_builder:ats_match", kwargs={"pk": rich.id}),
                {"job_description": "Python Django"},
            ).status_code,
            403,
        )

        # Authenticated owner sees ATS Readiness on list & view and runs Job Matcher
        self.client.force_login(self.owner)
        list_res = self.client.get(reverse("resume_builder:resume_list"))
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, f"ATS {rich_ats['score']}/100")

        view_res = self.client.get(reverse("resume_builder:resume_view", kwargs={"pk": rich.id}))
        self.assertEqual(view_res.status_code, 200)
        self.assertContains(view_res, "ATS Readiness")
        self.assertContains(view_res, "Job Matcher")

        # Empty JD validation
        empty_res = self.client.post(
            reverse("resume_builder:ats_match", kwargs={"pk": rich.id}),
            {"job_description": "   "},
        )
        self.assertEqual(empty_res.status_code, 400)

        # Alias match: JD asks for HTML5, Postgres, REST APIs, Docker; resume has HTML, PostgreSQL, REST
        import json as _json
        match_res = self.client.post(
            reverse("resume_builder:ats_match", kwargs={"pk": rich.id}),
            data=_json.dumps(
                {
                    "job_title": "Junior Python Django Developer",
                    "job_description": "Looking for Python, Django, HTML5, Postgres, REST APIs, and Docker skills.",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(match_res.status_code, 200)
        payload = match_res.json()
        self.assertTrue(payload["success"])
        m = payload["match"]
        self.assertIn("Docker", m["missing_keywords"])
        self.assertIn("Python", m["matched_keywords"])
        self.assertIn("Django", m["matched_keywords"])
        self.assertIn("HTML5", m["matched_keywords"])
        self.assertTrue(m["headline_aligned"])
        self.assertGreater(m["match_pct"], 70)
