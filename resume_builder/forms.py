from django import forms
from .models import Resume, Education, WorkExperience
from django.forms import inlineformset_factory

COUNTRY_CODES = [
    ('+91', 'India (+91)'),
    ('+1', 'USA/Canada (+1)'),
    ('+44', 'UK (+44)'),
    ('+61', 'Australia (+61)'),
    # ... add more as needed
]

class ResumeForm(forms.ModelForm):
    country_code = forms.ChoiceField(choices=COUNTRY_CODES, initial='+91')
    
    class Meta:
        model = Resume
        fields = ['full_name', 'email', 'country_code', 'phone']
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter your full name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'your.email@example.com'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '9876543210', 'style': 'flex: 1;'}),
        }
class ResumeSkillsForm(forms.ModelForm):
    """Form for skills step (step 4)"""
    class Meta:
        model = Resume
        fields = ['skills', 'projects', 'certifications']  # Add template
        widgets = {
            'skills': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'projects': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'certifications': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }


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