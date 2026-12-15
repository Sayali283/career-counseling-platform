import io
import os
import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import CustomUser
from .validators import validate_password

MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB (fits under Vercel serverless request limit)
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PIL_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGE_DIMENSION = 8000
AVATAR_TARGET_SIZE = (512, 512)

MAX_RESUME_BYTES = 4 * 1024 * 1024  # 4 MB (fits under Vercel serverless request limit)
ALLOWED_RESUME_EXTENSIONS = {".pdf", ".doc", ".docx"}
RESUME_MAGIC_PREFIXES = {
    ".pdf": (b"%PDF-",),
    ".docx": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    ".doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
}


def _validate_percentage(value, label: str):
    if value is not None and (value < 0 or value > 100):
        raise ValidationError(f"{label} must be between 0 and 100.")
    return value


def _validate_uploaded_file(uploaded_file, allowed_extensions: set[str], max_bytes: int, label: str):
    if not uploaded_file:
        return uploaded_file
    if uploaded_file.size == 0:
        raise ValidationError(f"Uploaded {label} file is empty.")
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in allowed_extensions:
        raise ValidationError(
            f"Unsupported {label} format '{ext}'. Allowed: {', '.join(sorted(allowed_extensions))}."
        )
    if uploaded_file.size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValidationError(f"{label} file size must not exceed {max_mb} MB.")
    return uploaded_file


def _optimize_profile_image(pic) -> SimpleUploadedFile:
    """Validate, auto-orient, resize, and strip EXIF metadata from an uploaded avatar."""
    pos = pic.tell()
    try:
        img = Image.open(pic)
        img.verify()
        pic.seek(0)
        img = Image.open(pic)
        if img.format not in ALLOWED_PIL_FORMATS:
            raise ValidationError("Uploaded profile picture must be a valid JPG, PNG, or WebP image.")
        if img.width > MAX_IMAGE_DIMENSION or img.height > MAX_IMAGE_DIMENSION:
            raise ValidationError("Uploaded profile picture dimensions are too large.")
        img = ImageOps.exif_transpose(img)
        img.thumbnail(AVATAR_TARGET_SIZE, Image.Resampling.LANCZOS)

        ext = os.path.splitext(pic.name)[1].lower()
        buf = io.BytesIO()
        if ext == ".png":
            out_img = img.convert("RGBA") if "A" in img.getbands() else img.convert("RGB")
            out_img.save(buf, format="PNG", optimize=True)
            out_ct = "image/png"
        elif ext == ".webp":
            out_img = img.convert("RGBA") if "A" in img.getbands() else img.convert("RGB")
            out_img.save(buf, format="WEBP", quality=85)
            out_ct = "image/webp"
        else:
            if "A" in img.getbands():
                bg = Image.new("RGB", img.size, (255, 255, 255))
                bg.paste(img.convert("RGBA"), mask=img.convert("RGBA").getchannel("A"))
                out_img = bg
            else:
                out_img = img.convert("RGB")
            out_img.save(buf, format="JPEG", quality=85, optimize=True)
            out_ct = "image/jpeg"

        return SimpleUploadedFile(os.path.basename(pic.name), buf.getvalue(), content_type=out_ct)
    except ValidationError:
        raise
    except (UnidentifiedImageError, Exception) as exc:
        raise ValidationError("Uploaded profile picture is not a valid image file.") from exc
    finally:
        try:
            pic.seek(pos)
        except Exception:
            pass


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
            return _optimize_profile_image(pic)
        return pic

    def clean_resume(self):
        resume_file = self.cleaned_data.get("resume")
        if resume_file and hasattr(resume_file, "content_type"):
            _validate_uploaded_file(
                resume_file, ALLOWED_RESUME_EXTENSIONS, MAX_RESUME_BYTES, "resume"
            )
            ext = os.path.splitext(resume_file.name)[1].lower()
            expected_prefixes = RESUME_MAGIC_PREFIXES.get(ext, ())
            if expected_prefixes:
                pos = resume_file.tell()
                try:
                    resume_file.seek(0)
                    header = resume_file.read(16)
                finally:
                    resume_file.seek(pos)
                if not any(header.startswith(prefix) for prefix in expected_prefixes):
                    raise ValidationError(
                        "Uploaded resume file content does not match its file extension."
                    )
        return resume_file

    def clean(self):
        cleaned = super().clean()
        stream = (cleaned.get("graduation_stream") or "").strip()
        other = (cleaned.get("other_graduation_stream") or "").strip()
        if stream == "Other" and not other:
            self.add_error("other_graduation_stream", "Please enter your graduation stream.")
        return cleaned
