import json
from unittest.mock import patch

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from career.models import CustomUser
from chatbot.models import ChatMessage, ChatSession


@override_settings(SECURE_SSL_REDIRECT=False)
class ChatbotTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user1 = CustomUser.objects.create_user(
            username="chat1",
            email="chat1@example.com",
            password="StrongPassword!123",
            full_name="Chat One",
        )
        self.user2 = CustomUser.objects.create_user(
            username="chat2",
            email="chat2@example.com",
            password="StrongPassword!123",
            full_name="Chat Two",
        )

    def tearDown(self):
        cache.clear()

    def test_chatbot_requires_login_and_csrf(self):
        anon = self.client.get(reverse("chatbot_page"))
        self.assertEqual(anon.status_code, 302)

        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user1)
        res = csrf_client.post(
            reverse("chat"),
            data=json.dumps({"message": "Hello"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 403)

    @patch.dict("os.environ", {"GOOGLE_API_KEY": ""})
    def test_chat_fallback_and_missing_key_behavior(self):
        self.client.force_login(self.user1)

        res_503 = self.client.post(
            reverse("chat"),
            data=json.dumps({"message": "How do I prepare for interviews?"}),
            content_type="application/json",
        )
        self.assertEqual(res_503.status_code, 503)

        res_fb = self.client.post(
            reverse("chat"),
            data=json.dumps({"message": "Tell me about cybersecurity"}),
            content_type="application/json",
        )
        self.assertEqual(res_fb.status_code, 200)
        self.assertTrue(res_fb.json().get("fallback"))
        self.assertIn("Cybersecurity", res_fb.json()["reply"])

    @patch.dict("os.environ", {"GOOGLE_API_KEY": "test-gemini-key"})
    @patch("chatbot.views._generate_gemini_reply")
    def test_multi_session_isolation_and_rate_limit(self, mock_generate):
        mock_generate.return_value = "Start with Python and SQL."

        self.client.force_login(self.user1)
        res1 = self.client.post(
            reverse("chat"),
            data=json.dumps({"message": "How do I start in data science?"}),
            content_type="application/json",
        )
        self.assertEqual(res1.status_code, 200)
        sid1 = res1.json()["session_id"]

        # Create a second session; first session remains intact
        new_res = self.client.post(reverse("new_chat"))
        self.assertEqual(new_res.status_code, 200)
        sid2 = new_res.json()["session"]["id"]
        self.assertNotEqual(sid1, sid2)
        self.assertEqual(ChatSession.objects.filter(user=self.user1).count(), 2)
        self.assertEqual(ChatMessage.objects.filter(session_id=sid1).count(), 2)

        # User 2 cannot access or delete User 1's session
        self.client.force_login(self.user2)
        self.assertEqual(
            self.client.get(reverse("get_messages"), {"session_id": sid1}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("delete_session", args=[sid1])).status_code,
            404,
        )

        # User 1 rate limit after 20 requests
        self.client.force_login(self.user1)
        for _ in range(19):
            self.client.post(
                reverse("chat"),
                data=json.dumps({"message": "ping", "session_id": sid2}),
                content_type="application/json",
            )
        limited = self.client.post(
            reverse("chat"),
            data=json.dumps({"message": "overflow", "session_id": sid2}),
            content_type="application/json",
        )
        self.assertEqual(limited.status_code, 429)

    def test_chat_validation_rejects_oversized_messages(self):
        self.client.force_login(self.user1)
        res = self.client.post(
            reverse("chat"),
            data=json.dumps({"message": "x" * 2001}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
