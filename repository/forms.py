from django import forms
from django.forms.widgets import SelectDateWidget
import datetime

from .models import Credential, Dataset


class DatasetForm(forms.ModelForm):
    class Meta:
        model = Dataset
        fields = ['title', 'visibility', 'data_file', 'allow_download']


class CredentialForm(forms.ModelForm):
    # Render `issued_at` as three select boxes (day/month/year).
    issued_at = forms.DateField(
        required=False,
        widget=SelectDateWidget(years=range(datetime.date.today().year, datetime.date.today().year - 31, -1))
    )

    class Meta:
        model = Credential
        # Remove `visibility` so credentials are private by default.
        fields = ['title', 'issuer', 'credential_file', 'issued_at', 'allow_download']


class ProfileSettingsForm(forms.Form):
    username = forms.CharField(required=False, disabled=True, help_text='Your login name is fixed.')
    email = forms.EmailField(required=False, help_text='Email used for account messages and API profile claims.')
    first_name = forms.CharField(required=False, max_length=150)
    last_name = forms.CharField(required=False, max_length=150)
    department = forms.CharField(max_length=100, help_text='Department, faculty, or unit affiliation.')
    is_reviewer = forms.BooleanField(required=False, help_text='Reviewer status may only be assigned by an administrator.')

    def __init__(self, *args, is_staff=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_staff:
            self.fields['is_reviewer'].disabled = True
