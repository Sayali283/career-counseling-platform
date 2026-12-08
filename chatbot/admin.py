from django.contrib import admin

from .models import ChatMessage


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "sender", "timestamp")
    list_filter = ("sender",)
    search_fields = ("user__username", "message")
    ordering = ("-timestamp",)
