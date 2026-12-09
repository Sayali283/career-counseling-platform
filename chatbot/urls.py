from django.urls import path

from . import views

urlpatterns = [
    path("", views.chatbot_page, name="chatbot_page"),
    path("chat/", views.chat, name="chat"),
    path("get_messages/", views.get_messages, name="get_messages"),
    path("new_chat/", views.new_chat, name="new_chat"),
    path("sessions/", views.get_sessions, name="get_sessions"),
    path("sessions/<int:session_id>/delete/", views.delete_session, name="delete_session"),
]
