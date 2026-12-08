import os
import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm
from django.core.exceptions import ValidationError

from .models import CustomUser, UserProfile
from .validators import validate_password

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

MAX_RESUME_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_RESUME_EXTENSIONS = {".pdf", ".doc", ".docx"}


def _validate_percentage(value, label: str):
    if value is not None and (value < 0 or value > 100):
        raise ValidationError(f"{label} must be between 0 and 100.")
    return value


def _validate_uploaded_file(uploaded_file, allowed_extensions: set[str], max_bytes: int, label: str):
    if not uploaded_file:
        return uploaded_file
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in allowed_extensions:
        raise ValidationError(
            f"Unsupported {label} format '{ext}'. Allowed: {', '.join(sorted(allowed_extensions))}."
        )
    if uploaded_file.size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValidationError(f"{label} file size must not exceed {max_mb} MB.")
    return uploaded_file


class CustomUserCreationForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = CustomUser
        fields = ["username", "email", "full_name", "password1", "password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        placeholders = {
            "username": "Enter your username",
            "email": "Enter your email",
            "full_name": "Enter your full name",
            "password1": "Enter your password",
            "password2": "Confirm your password",
        }
        for field_name, field in self.fields.items():
            field.widget.attrs.update({"class": "form-control"})
            if field_name in placeholders:
                field.widget.attrs.update({"placeholder": placeholders[field_name]})
            if field_name in ("username", "email", "full_name"):
                field.initial = ""

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if CustomUser.objects.filter(username__iexact=username).exists():
            raise ValidationError("Username already exists. Please choose another.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise ValidationError("Email already registered. Please use another.")
        return email

    def clean_full_name(self):
        full_name = self.cleaned_data.get("full_name", "").strip()
        if not full_name:
            raise ValidationError("Full name is required.")
        if not re.match(r"^[A-Za-z\s.'-]+$", full_name):
            raise ValidationError("Full name contains unsupported characters.")
        return full_name

    def clean_password1(self):
        password = self.cleaned_data.get("password1")
        validate_password(password)
        return password


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Username or Email",
        widget=forms.TextInput(
            attrs={
                "autofocus": True,
                "class": "form-control",
                "placeholder": "Username or Email",
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Password",
            }
        ),
    )


class ProfileForm(forms.ModelForm):
    GRADUATION_STREAM_CHOICES = [
        ("", "-- Select Graduation Stream --"),
        ("BSc Computer Science", "BSc Computer Science"),
        ("BSc IT", "BSc IT"),
        ("BCA", "BCA"),
        ("BTech Computer Science", "BTech Computer Science"),
        ("BTech IT", "BTech IT"),
        ("BE Computer Science", "BE Computer Science"),
        ("BE IT", "BE IT"),
        ("BSc Software Engineering", "BSc Software Engineering"),
        ("BSc Data Science", "BSc Data Science"),
        ("BSc AI & ML", "BSc AI & ML"),
        ("BSc Cybersecurity", "BSc Cybersecurity"),
        ("BTech AI & Data Science", "BTech AI & Data Science"),
        ("BTech Cybersecurity", "BTech Cybersecurity"),
        ("BSc Computer Applications", "BSc Computer Applications"),
        ("BSc", "BSc"),
        ("BCom", "BCom"),
        ("BA", "BA"),
        ("BBA", "BBA"),
        ("BMS", "BMS"),
        ("Other", "Other"),
    ]

    graduation_stream = forms.ChoiceField(choices=GRADUATION_STREAM_CHOICES, required=False)
    other_graduation_stream = forms.CharField(required=False, max_length=100)

    class Meta:
        model = CustomUser
        fields = [
            "full_name",
            "email",
            "profile_picture",
            "tenth_percentage",
            "twelfth_percentage",
            "graduation_percentage",
            "graduation_year",
            "graduation_stream",
            "resume",
        ]
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "readonly": "readonly"}),
            "profile_picture": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "resume": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "tenth_percentage": forms.NumberInput(attrs={"class": "form-control"}),
            "twelfth_percentage": forms.NumberInput(attrs={"class": "form-control"}),
            "graduation_percentage": forms.NumberInput(attrs={"class": "form-control"}),
            "graduation_year": forms.NumberInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Prevent email tampering via POST
        self.fields["email"].disabled = True
        current_stream = self.instance.graduation_stream
        if current_stream and current_stream not in dict(self.GRADUATION_STREAM_CHOICES):
            self.initial["graduation_stream"] = "Other"
            self.initial["other_graduation_stream"] = current_stream

    def clean_tenth_percentage(self):
        return _validate_percentage(self.cleaned_data.get("tenth_percentage"), "10th Percentage")

    def clean_twelfth_percentage(self):
        return _validate_percentage(self.cleaned_data.get("twelfth_percentage"), "12th Percentage")

    def clean_graduation_percentage(self):
        return _validate_percentage(
            self.cleaned_data.get("graduation_percentage"), "Graduation Percentage"
        )

    def clean_profile_picture(self):
        pic = self.cleaned_data.get("profile_picture")
        # Only validate newly uploaded files (FieldFile on instance does not have content_type)
        if pic and hasattr(pic, "content_type"):
            _validate_uploaded_file(pic, ALLOWED_IMAGE_EXTENSIONS, MAX_IMAGE_BYTES, "profile picture")
        return pic

    def clean_resume(self):
        resume_file = self.cleaned_data.get("resume")
        if resume_file and hasattr(resume_file, "content_type"):
            _validate_uploaded_file(
                resume_file, ALLOWED_RESUME_EXTENSIONS, MAX_RESUME_BYTES, "resume"
            )
        return resume_file

    def clean(self):
        cleaned = super().clean()
        stream = (cleaned.get("graduation_stream") or "").strip()
        other = (cleaned.get("other_graduation_stream") or "").strip()
        if stream == "Other" and not other:
            self.add_error("other_graduation_stream", "Please enter your graduation stream.")
        return cleaned


class CustomPasswordChangeForm(PasswordChangeForm):
    old_password = forms.CharField(
        label="Old Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Old Password"}),
    )
    new_password1 = forms.CharField(
        label="New Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "New Password"}),
    )
    new_password2 = forms.CharField(
        label="Confirm New Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "placeholder": "Confirm New Password"}
        ),
    )


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ["first_name", "email", "profile_picture"]


class UserProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ["other_graduation_stream"]
        widgets = {
            "other_graduation_stream": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Enter your graduation stream manually",
                }
            ),
        }
