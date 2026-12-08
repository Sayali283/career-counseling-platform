import json
from unittest.mock import Mock, patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from career.models import CustomUser
from chatbot.models import ChatMessage


@override_settings(SECURE_SSL_REDIRECT=False)
class ChatbotTests(TestCase):
    def setUp(self):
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

        # Unmatched topic without API key -> 503
        res_503 = self.client.post(
            reverse("chat"),
            data=json.dumps({"message": "How do I prepare for interviews?"}),
            content_type="application/json",
        )
        self.assertEqual(res_503.status_code, 503)

        # Matched career topic without API key -> helpful fallback from careers.json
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
    def test_chat_with_mocked_gemini_and_user_isolation(self, mock_generate):
        mock_generate.return_value = "Start with Python and SQL."

        self.client.force_login(self.user1)
        res = self.client.post(
            reverse("chat"),
            data=json.dumps({"message": "How do I start in data science?"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["reply"], "Start with Python and SQL.")
        self.assertEqual(ChatMessage.objects.filter(user=self.user1).count(), 2)

        # User 2 does not see User 1 messages
        self.client.force_login(self.user2)
        msgs = self.client.get(reverse("get_messages"))
        self.assertEqual(msgs.status_code, 200)
        self.assertEqual(msgs.json()["messages"], [])

        # Clearing User 2 chat does not delete User 1 chat
        clear = self.client.post(reverse("new_chat"))
        self.assertEqual(clear.status_code, 200)
        self.assertEqual(ChatMessage.objects.filter(user=self.user1).count(), 2)

    def test_chat_validation_rejects_oversized_messages(self):
        self.client.force_login(self.user1)
        res = self.client.post(
            reverse("chat"),
            data=json.dumps({"message": "x" * 2001}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
