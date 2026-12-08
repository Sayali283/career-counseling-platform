from django.test import Client, TestCase, override_settings
from django.urls import reverse

from career.models import CustomUser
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

    def test_full_four_step_creation_and_edit_flow(self):
        self.client.force_login(self.owner)

        # Step 1: Personal info
        res1 = self.client.post(
            reverse("resume_builder:resume_create"),
            {
                "full_name": "Owner User",
                "email": "owner@example.com",
                "country_code": "+91",
                "phone": "9876543210",
            },
        )
        resume = Resume.objects.get(user=self.owner)
        self.assertRedirects(
            res1, reverse("resume_builder:resume_education", kwargs={"resume_id": resume.id})
        )

        # Step 2: Education formset
        res2 = self.client.post(
            reverse("resume_builder:resume_education", kwargs={"resume_id": resume.id}),
            {
                "educations-TOTAL_FORMS": "1",
                "educations-INITIAL_FORMS": "0",
                "educations-MIN_NUM_FORMS": "0",
                "educations-MAX_NUM_FORMS": "1000",
                "educations-0-level": "graduation",
                "educations-0-degree": "BTech CS",
                "educations-0-institution": "ABC Institute",
                "educations-0-year": "2025",
                "educations-0-grade": "8.9 CGPA",
            },
        )
        self.assertRedirects(
            res2, reverse("resume_builder:resume_experience", kwargs={"resume_id": resume.id})
        )
        self.assertEqual(Education.objects.filter(resume=resume).count(), 1)

        # Step 3: Experience formset (uses related_name 'experiences')
        res3 = self.client.post(
            reverse("resume_builder:resume_experience", kwargs={"resume_id": resume.id}),
            {
                "experiences-TOTAL_FORMS": "1",
                "experiences-INITIAL_FORMS": "0",
                "experiences-MIN_NUM_FORMS": "0",
                "experiences-MAX_NUM_FORMS": "1000",
                "experiences-0-job_title": "Backend Intern",
                "experiences-0-company": "Tech Corp",
                "experiences-0-start_date": "01/2025",
                "experiences-0-end_date": "06/2025",
                "experiences-0-description": "Built Django APIs.",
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
        resume.refresh_from_db()
        self.assertEqual(resume.projects, "Career Platform")

        # Edit personal info without creating a duplicate resume
        edit_redirect = self.client.get(
            reverse("resume_builder:resume_edit", kwargs={"pk": resume.id})
        )
        self.assertRedirects(
            edit_redirect,
            reverse("resume_builder:resume_edit_personal", kwargs={"resume_id": resume.id}),
        )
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
