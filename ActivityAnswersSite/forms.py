from django import forms

from .models import Answer, Comment, Question, User, Game

MIN_PASSWORD_LENGTH = 8


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ['game_id', 'title', 'body']
        labels = {'game_id': 'Game'}
        widgets = {
            'title': forms.TextInput(attrs={'maxlength': 200}),
            'body': forms.Textarea(attrs={'rows': 6}),
        }


class AnswerForm(forms.ModelForm):
    class Meta:
        model = Answer
        fields = ['body']
        labels = {'body': 'Your answer'}
        widgets = {'body': forms.Textarea(attrs={'rows': 4})}


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ['body']
        labels = {'body': 'Comment'}
        widgets = {'body': forms.TextInput()}


class LoginForm(forms.Form):
    username = forms.CharField(max_length=50)
    password = forms.CharField(widget=forms.PasswordInput)


class SignupForm(forms.Form):
    username = forms.CharField(max_length=50)
    email = forms.EmailField(max_length=255)
    password1 = forms.CharField(widget=forms.PasswordInput, label='Password')
    password2 = forms.CharField(widget=forms.PasswordInput, label='Password (again)')

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError('That username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with that email already exists.')
        return email

    def clean(self):
        cleaned = self.cleaned_data
        if cleaned.get('password1') and cleaned.get('password2') and cleaned['password1'] != cleaned['password2']:
            raise forms.ValidationError('The two passwords do not match.')
        return cleaned

    def clean_password2(self):
        password = self.cleaned_data.get('password2') or self.data.get('password2', '')
        if password and len(password) < MIN_PASSWORD_LENGTH:
            raise forms.ValidationError(f'Password must be at least {MIN_PASSWORD_LENGTH} characters long.')
        return password


class SettingsForm(forms.Form):
    """Account settings: username and email. The user itself is passed in by the view."""

    username = forms.CharField(max_length=50)
    email = forms.EmailField(max_length=255)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user:
            self.fields['username'].initial = user.username
            self.fields['email'].initial = user.email

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError('That username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError('An account with that email already exists.')
        return email


class PasswordChangeForm(forms.Form):
    current_password = forms.CharField(widget=forms.PasswordInput)
    new_password1 = forms.CharField(widget=forms.PasswordInput, label='New password')
    new_password2 = forms.CharField(widget=forms.PasswordInput, label='New password (again)')

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_current_password(self):
        password = self.cleaned_data['current_password']
        from django.contrib.auth.hashers import check_password
        if not (self.user and check_password(password, self.user.password)):
            raise forms.ValidationError('Wrong current password.')
        return password

    def clean(self):
        cleaned = self.cleaned_data
        p1, p2 = cleaned.get('new_password1'), cleaned.get('new_password2')
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError('The two passwords do not match.')
        return cleaned

    def clean_new_password2(self):
        password = self.cleaned_data.get('new_password2') or self.data.get('new_password2', '')
        if password and len(password) < MIN_PASSWORD_LENGTH:
            raise forms.ValidationError(f'Password must be at least {MIN_PASSWORD_LENGTH} characters long.')
        return password

class GameRequestForm(forms.ModelForm):
    class Meta:
        model = Game
        fields = ['title', 'platform', 'release_year']
        widgets = {
            'title': forms.TextInput(attrs={'maxlength': 50}),
            'platform': forms.TextInput(attrs={'maxlength': 50}),
            'release_year': forms.NumberInput(attrs={'maxlength': 4}),
        }