from django.contrib import messages
from django.contrib.auth.hashers import check_password
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from .auth import get_current_user, login_required, login_user, logout_user, is_admin
from .forms import AnswerForm, CommentForm, LoginForm, QuestionForm
from .models import Answer, Comment, Game, Guide, Question, User


class Home(View):
    def get(self, request):
        context = {
            'games': Game.objects.order_by('title'),
            'recent_questions': Question.objects.select_related('game_id').order_by('-created_at')[:5],
            'recent_guides': Guide.objects.select_related('game_id').order_by('-created_at')[:5],
        }
        return render(request, 'home.html', context)


class Games(View):
    """All games, with question/guide counts. ?q= filters by title or platform."""

    def get(self, request):
        query = request.GET.get('q', '').strip()
        games = Game.objects.annotate(
            question_count=Count('question', distinct=True),
            guide_count=Count('guide', distinct=True),
        ).order_by('title')
        if query:
            games = games.filter(title__icontains=query) | games.filter(platform__icontains=query)
        return render(request, 'games.html', {'games': games, 'query': query})


class GameDetail(View):
    """One game with its questions and guides. Each visit counts as a view."""

    def get(self, request, game_id):
        game = get_object_or_404(Game, pk=game_id)
        Game.objects.filter(pk=game_id).update(views=F('views') + 1)
        game.refresh_from_db(fields=['views'])

        questions = (Question.objects.filter(game_id=game)
                     .select_related('author_id')
                     .annotate(answer_count=Count('answer'))
                     .order_by('-created_at'))
        guides = Guide.objects.filter(game_id=game).select_related('author_id').order_by('-created_at')
        return render(request, 'game_detail.html', {'game': game, 'questions': questions, 'guides': guides})


class Questions(View):
    """All questions. Filters: ?q= (title/body search), ?game=<id>, ?status=open|solved."""

    def get(self, request):
        query = request.GET.get('q', '').strip()
        game_id = request.GET.get('game', '')
        status = request.GET.get('status', '')

        questions = (Question.objects.select_related('game_id', 'author_id')
                     .annotate(answer_count=Count('answer'))
                     .order_by('-created_at'))
        if query:
            questions = questions.filter(Q(title__icontains=query) | Q(body__icontains=query))
        if game_id.isdigit():
            questions = questions.filter(game_id=int(game_id))
        if status in ('open', 'solved'):
            questions = questions.filter(status=status)

        return render(request, 'questions.html', {
            'questions': questions,
            'games': Game.objects.order_by('title'),
            'query': query,
            'selected_game': game_id,
            'selected_status': status,
        })


class QuestionDetail(View):
    """A question with its answers and comments. Logged-in users can answer and comment."""

    def get(self, request, question_id):
        question = get_object_or_404(Question, pk=question_id)
        Question.objects.filter(pk=question_id).update(views=F('views') + 1)
        question.refresh_from_db(fields=['views'])
        return self._render(request, question, AnswerForm(), CommentForm())

    @login_required
    def post(self, request, question_id):
        question = get_object_or_404(Question, pk=question_id)
        user = get_current_user(request)
        action = request.POST.get('action')

        if action == 'answer':
            form = AnswerForm(request.POST)
            if not form.is_valid():
                return self._render(request, question, form, CommentForm())
            answer = form.save(commit=False)
            answer.question_id = question
            answer.author_id = user
            answer.save()
            messages.success(request, 'Answer posted.')

        elif action == 'comment':
            form = CommentForm(request.POST)
            if not form.is_valid():
                return self._render(request, question, AnswerForm(), form)
            comment = form.save(commit=False)
            comment.author_id = user
            answer_id = request.POST.get('answer_id', '')
            if answer_id.isdigit():
                comment.answer_id = get_object_or_404(Answer, pk=int(answer_id), question_id=question)
            else:
                comment.question_id = question
            comment.save()
            messages.success(request, 'Comment posted.')

        return redirect('question_detail', question_id=question.pk)

    def _render(self, request, question, answer_form, comment_form):
        answers = (Answer.objects.filter(question_id=question)
                   .select_related('author_id')
                   .prefetch_related('comment_set__author_id')
                   .order_by('-is_accepted', '-likes', 'created_at'))
        question_comments = (Comment.objects.filter(question_id=question, answer_id__isnull=True)
                             .select_related('author_id').order_by('created_at'))
        return render(request, 'question_detail.html', {
            'question': question,
            'answers': answers,
            'question_comments': question_comments,
            'answer_form': answer_form,
            'comment_form': comment_form,
        })


class AskQuestion(View):
    """Post a new question. ?game=<id> preselects the game."""

    @login_required
    def get(self, request):
        initial = {}
        if request.GET.get('game', '').isdigit():
            initial['game_id'] = int(request.GET['game'])
        return render(request, 'question_form.html', {'form': QuestionForm(initial=initial)})

    @login_required
    def post(self, request):
        form = QuestionForm(request.POST)
        if not form.is_valid():
            return render(request, 'question_form.html', {'form': form})
        question = form.save(commit=False)
        question.author_id = get_current_user(request)
        question.status = 'open'
        question.save()
        messages.success(request, 'Question posted.')
        return redirect('question_detail', question_id=question.pk)


class Guides(View):
    def get(self, request):
        return render(request, 'guides.html')


class Login(View):
    def get(self, request):
        return render(request, 'login.html', {'form': LoginForm(), 'next': request.GET.get('next', '')})

    def post(self, request):
        form = LoginForm(request.POST)
        next_url = request.POST.get('next', '')
        if form.is_valid():
            user = User.objects.filter(username=form.cleaned_data['username']).first()
            if user and check_password(form.cleaned_data['password'], user.password):
                login_user(request, user)
                if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                    next_url = 'home'
                return redirect(next_url or 'home')
            form.add_error(None, 'Wrong username or password.')
        return render(request, 'login.html', {'form': form, 'next': next_url})


class Logout(View):
    def post(self, request):
        logout_user(request)
        return redirect('home')

class AdminPage(View):
    def get(self, request):
        user = get_current_user(request)
        if is_admin(user):
            print("This user is an admin")
        else:
            print("This user is not an admin")
        return render(request, )
