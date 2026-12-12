import re
from urllib.parse import urlparse

from django import forms
from .models import Resume, Education, WorkExperience
from django.forms import inlineformset_factory

COUNTRY_CODES = [
    ('+91', 'India (+91)'),
    ('+1', 'USA / Canada (+1)'),
    ('+44', 'UK (+44)'),
    ('+61', 'Australia (+61)'),
    ('+971', 'UAE (+971)'),
    ('+65', 'Singapore (+65)'),
    ('+49', 'Germany (+49)'),
    ('+33', 'France (+33)'),
    ('+81', 'Japan (+81)'),
    ('+41', 'Switzerland (+41)'),
]


class ResumeForm(forms.ModelForm):
    MAX_SUMMARY_LENGTH = 600

    country_code = forms.ChoiceField(choices=COUNTRY_CODES, initial='+91')
    linkedin_url = forms.URLField(
        required=False,
        assume_scheme='https',
        widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://linkedin.com/in/yourname'}),
    )
    github_url = forms.URLField(
        required=False,
        assume_scheme='https',
        widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://github.com/yourusername'}),
    )
    portfolio_url = forms.URLField(
        required=False,
        assume_scheme='https',
        widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://yourportfolio.dev'}),
    )

    class Meta:
        model = Resume
        fields = [
            'full_name',
            'headline',
            'email',
            'country_code',
            'phone',
            'location',
            'linkedin_url',
            'github_url',
            'portfolio_url',
            'summary',
        ]
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter your full name'}),
            'headline': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Aspiring Web Developer · Final-Year CS Student'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'your.email@example.com'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '9876543210', 'inputmode': 'tel'}),
            'location': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Pune, India'}),
            'summary': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'Briefly highlight your strengths, key projects, and the role you are targeting.',
                }
            ),
        }

    def clean_full_name(self):
        return (self.cleaned_data.get('full_name') or '').strip()

    def clean_headline(self):
        return (self.cleaned_data.get('headline') or '').strip()

    def clean_location(self):
        return (self.cleaned_data.get('location') or '').strip()

    def clean_phone(self):
        raw = (self.cleaned_data.get('phone') or '').strip()
        digits = re.sub(r'[\s\-().+]', '', raw)
        if not re.fullmatch(r'\d{7,15}', digits):
            raise forms.ValidationError('Enter a valid phone number containing 7 to 15 digits.')
        return digits

    def _clean_web_url(self, field_name):
        val = (self.cleaned_data.get(field_name) or '').strip()
        if not val:
            return ''
        parsed = urlparse(val)
        if parsed.scheme not in {'http', 'https'} or not parsed.netloc:
            raise forms.ValidationError('Enter a valid http:// or https:// URL.')
        return val

    def clean_linkedin_url(self):
        return self._clean_web_url('linkedin_url')

    def clean_github_url(self):
        return self._clean_web_url('github_url')

    def clean_portfolio_url(self):
        return self._clean_web_url('portfolio_url')

    def clean_summary(self):
        val = (self.cleaned_data.get('summary') or '').replace('\r\n', '\n').strip()
        if len(val) > self.MAX_SUMMARY_LENGTH:
            raise forms.ValidationError(
                f'Professional Summary must be {self.MAX_SUMMARY_LENGTH} characters or fewer (currently {len(val)}).'
            )
        return val
class ResumeSkillsForm(forms.ModelForm):
    """Form for skills, projects, and certifications (step 4)."""
    MAX_TEXT_LENGTH = 1000

    class Meta:
        model = Resume
        fields = ['skills', 'projects', 'certifications']
        widgets = {
            'skills': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'e.g., Python, Django, JavaScript, SQL, Git',
                }
            ),
            'projects': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'One per line, e.g., Path Mentor — Built with Django, PostgreSQL & Gemini AI',
                }
            ),
            'certifications': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'One per line, e.g., AWS Cloud Practitioner',
                }
            ),
        }

    def _clean_limited_text(self, field_name, label):
        raw = (self.cleaned_data.get(field_name) or '').replace('\r\n', '\n').strip()
        if len(raw) > self.MAX_TEXT_LENGTH:
            raise forms.ValidationError(
                f"{label} must be {self.MAX_TEXT_LENGTH} characters or fewer (currently {len(raw)})."
            )
        return raw

    def clean_skills(self):
        raw = self._clean_limited_text('skills', 'Technical Skills')
        if not raw:
            return ''
        # Preserve categorized lines ("Languages: Python, SQL") while normalizing flat lists cleanly
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if any(Resume._parse_skill_category(ln)[0] for ln in lines):
            return '\n'.join(lines)
        return ', '.join(Resume._split_skill_tokens(', '.join(lines)))

    def clean_projects(self):
        return self._clean_limited_text('projects', 'Key Projects')

    def clean_certifications(self):
        return self._clean_limited_text('certifications', 'Certifications & Achievements')


class EducationForm(forms.ModelForm):
    class Meta:
        model = Education
        fields = ['level', 'degree', 'institution', 'year', 'grade', 'order']
        widgets = {
            'level': forms.Select(attrs={'class': 'form-control'}),
            'degree': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., B.Tech Computer Science'}),
            'institution': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Institution name'}),
            'year': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Year of completion'}),
            'grade': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Percentage/CGPA'}),
            'order': forms.HiddenInput(),
        }

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('DELETE'):
            return cleaned_data

        level = cleaned_data.get('level')
        degree = (cleaned_data.get('degree') or '').strip()
        cleaned_data['degree'] = degree

        if level and level not in Education.SCHOOL_LEVELS and not degree:
            self.add_error('degree', 'Please enter your degree, diploma, or certificate name.')

        return cleaned_data


class WorkExperienceForm(forms.ModelForm):
    class Meta:
        model = WorkExperience
        fields = ['job_title', 'company', 'start_date', 'end_date', 'description', 'order']
        widgets = {
            'job_title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Software Developer'}),
            'company': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Company name'}),
            'start_date': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'MM/YYYY'}),
            'end_date': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'MM/YYYY or Present'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Describe your responsibilities and achievements'}),
            'order': forms.HiddenInput(),
        }


# Formsets for multiple education/experience entries
EducationFormSet = inlineformset_factory(
    Resume, Education, 
    form=EducationForm, 
    extra=1,  # One empty form by default
    can_delete=True
)

WorkExperienceFormSet = inlineformset_factory(
    Resume, WorkExperience,
    form=WorkExperienceForm,
    extra=1,
    can_delete=True
)