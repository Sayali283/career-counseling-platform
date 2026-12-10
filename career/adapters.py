from allauth.socialaccount.adapter import DefaultSocialAccountAdapter


class NoPromptSocialAccountAdapter(DefaultSocialAccountAdapter):
    """Populate full_name from provider profile data during social signup."""

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        if not getattr(user, "full_name", ""):
            extra = getattr(getattr(sociallogin, "account", None), "extra_data", None) or {}
            full_name = (
                data.get("name")
                or extra.get("name")
                or f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
            )
            if full_name:
                user.full_name = full_name.strip()[:255]
        return user
