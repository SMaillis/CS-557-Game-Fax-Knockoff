from django import forms

from .models import Answer, Comment, Question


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
