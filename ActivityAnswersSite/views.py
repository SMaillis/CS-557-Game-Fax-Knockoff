from django.contrib import messages
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import PermissionDenied
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from .auth import get_current_user, login_required, login_user, logout_user, is_admin
from .forms import (AnswerForm, CommentForm, LoginForm, PasswordChangeForm, QuestionForm,
                    SettingsForm, SignupForm, GameRequestForm)
from .models import Admin, Answer, Comment, Game, Guide, Question, RegularUser, User


def can_manage(user, author):
    """Authors can manage their own posts; admins can manage anyone's."""
    return user == author or is_admin(user)


VOTES_SESSION_KEY = 'votes'


def apply_vote(request, post, kind, value):
    """Like/dislike a question or answer. Voting the same way again removes the vote,
    voting the other way switches it. The schema only stores counts, so each user's
    votes are remembered in their session to stop repeat voting."""
    votes = request.session.get(VOTES_SESSION_KEY, {})
    key = f'{kind}:{post.pk}'
    previous = votes.get(key)
    model = type(post)

    changes = {}
    if previous == value:
        changes[f'{value}s'] = F(f'{value}s') - 1
        del votes[key]
    else:
        changes[f'{value}s'] = F(f'{value}s') + 1
        if previous:
            changes[f'{previous}s'] = F(f'{previous}s') - 1
        votes[key] = value
    model.objects.filter(pk=post.pk).update(**changes)
    request.session[VOTES_SESSION_KEY] = votes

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

        elif action == 'delete_question':
            if not can_manage(user, question.author_id):
                messages.error(request, 'You can only delete your own questions.')
            else:
                question.delete()
                messages.success(request, 'Question deleted.')
                return redirect('questions')

        elif action == 'delete_answer':
            answer = get_object_or_404(Answer, pk=request.POST.get('answer_id'), question_id=question)
            if not can_manage(user, answer.author_id):
                messages.error(request, 'You can only delete your own answers.')
            else:
                answer.delete()
                messages.success(request, 'Answer deleted.')

        elif action == 'delete_comment':
            comment = get_object_or_404(
                Comment.objects.filter(Q(question_id=question) | Q(answer_id__question_id=question)),
                pk=request.POST.get('comment_id'))
            if not can_manage(user, comment.author_id):
                messages.error(request, 'You can only delete your own comments.')
            else:
                comment.delete()
                messages.success(request, 'Comment deleted.')

        elif action == 'accept_answer':
            answer = get_object_or_404(Answer, pk=request.POST.get('answer_id'), question_id=question)
            if not can_manage(user, question.author_id):
                messages.error(request, 'Only the person who asked or an admin can accept an answer.')
            elif answer.is_accepted:
                answer.is_accepted = False
                answer.save(update_fields=['is_accepted'])
                question.status = 'open'
                question.save(update_fields=['status'])
                messages.success(request, 'Answer unaccepted. Question reopened.')
            else:
                Answer.objects.filter(question_id=question).update(is_accepted=False)
                answer.is_accepted = True
                answer.save(update_fields=['is_accepted'])
                question.status = 'solved'
                question.save(update_fields=['status'])
                messages.success(request, 'Answer accepted. Question marked solved.')

        elif action == 'vote':
            value = request.POST.get('value')
            if value not in ('like', 'dislike'):
                messages.error(request, 'Invalid vote.')
            else:
                if request.POST.get('answer_id'):
                    post = get_object_or_404(Answer, pk=request.POST.get('answer_id'), question_id=question)
                    kind = 'answer'
                else:
                    post, kind = question, 'question'
                if post.author_id == user:
                    messages.error(request, "You can't vote on your own post.")
                else:
                    apply_vote(request, post, kind, value)

        return redirect('question_detail', question_id=question.pk)

    def _render(self, request, question, answer_form, comment_form):
        answers = (Answer.objects.filter(question_id=question)
                   .select_related('author_id')
                   .prefetch_related('comment_set__author_id')
                   .order_by('-is_accepted', '-likes', 'created_at'))
        question_comments = (Comment.objects.filter(question_id=question, answer_id__isnull=True)
                             .select_related('author_id').order_by('created_at'))
        votes = request.session.get(VOTES_SESSION_KEY, {})
        answers = list(answers)
        for a in answers:
            a.my_vote = votes.get(f'answer:{a.pk}')
        user = get_current_user(request)
        return render(request, 'question_detail.html', {
            'question': question,
            'question_vote': votes.get(f'question:{question.pk}'),
            'can_accept': can_manage(user, question.author_id) if user else False,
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
        query = request.GET.get('q', '').strip()
        game_id = request.GET.get('game', '')
    
        guides = Guide.objects.select_related('game_id', 'author_id').order_by('-created_at')

        if query:
            guides = guides.filter(Q(title__icontains=query) | Q(body__icontains=query))

        if game_id.isdigit():
            guides = guides.filter(game_id=int(game_id))
        return render(request, 'guides.html', {
            'guides': guides, 
            'query': query, 
            'games': Game.objects.order_by('title'), 
            'selected_game': game_id,
        })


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



class Signup(View):
    """Create a new regular user account, then log straight in."""

    def get(self, request):
        if get_current_user(request):
            return redirect('home')
        return render(request, 'signup.html', {'form': SignupForm()})

    def post(self, request):
        form = SignupForm(request.POST)
        if not form.is_valid():
            return render(request, 'signup.html', {'form': form})
        data = form.cleaned_data
        user = User.objects.create(
            username=data['username'],
            email=data['email'],
            password=make_password(data['password1']),
        )
        RegularUser.objects.create(user_id=user, reputation=0)
        login_user(request, user)
        messages.success(request, f'Welcome, {user.username}! Your account is ready.')
        return redirect('home')


class AccountSettings(View):
    """Update username/email and change password. Username changes don't break
    sessions because login is keyed on user_id, not username."""

    @login_required
    def get(self, request):
        user = get_current_user(request)
        return render(request, 'settings.html', {
            'user': user,
            'settings_form': SettingsForm(user=user),
            'password_form': PasswordChangeForm(user=user),
        })

    @login_required
    def post(self, request):
        user = get_current_user(request)
        action = request.POST.get('action')

        if action == 'details':
            settings_form = SettingsForm(request.POST, user=user)
            if settings_form.is_valid():
                user.username = settings_form.cleaned_data['username']
                user.email = settings_form.cleaned_data['email']
                user.save()
                messages.success(request, 'Account details updated.')
                return redirect('account_settings')
            return render(request, 'settings.html', {
                'user': user,
                'settings_form': settings_form,
                'password_form': PasswordChangeForm(user=user),
            })

        elif action == 'password':
            password_form = PasswordChangeForm(request.POST, user=user)
            if password_form.is_valid():
                user.password = make_password(password_form.cleaned_data['new_password1'])
                user.save()
                messages.success(request, 'Password changed.')
                return redirect('account_settings')
            return render(request, 'settings.html', {
                'user': user,
                'settings_form': SettingsForm(user=user),
                'password_form': password_form,
            })

        return redirect('account_settings')


class AdminTools(View):
    """Post moderation and user management for admin accounts only.
    All actions are plain CRUD on existing tables -- no schema changes."""

    @login_required
    def get(self, request):
        admin_user = get_current_user(request)
        if not is_admin(admin_user):
            raise PermissionDenied

        questions = (Question.objects.select_related('author_id', 'game_id')
                     .annotate(answer_count=Count('answer'))
                     .order_by('-created_at')[:50])
        answers = (Answer.objects.select_related('author_id', 'question_id')
                   .order_by('-created_at')[:50])
        comments = (Comment.objects.select_related('author_id', 'question_id', 'answer_id')
                    .order_by('-created_at')[:50])

        games = Game.objects.all().order_by('game_id')

        users = []
        for u in User.objects.order_by('-created_at')[:100]:
            regular = RegularUser.objects.filter(user_id=u).first()
            users.append({
                'user': u,
                'reputation': regular.reputation if regular else 0,
                'is_admin': Admin.objects.filter(user_id=u).exists(),
            })

        return render(request, 'admin_tools.html', {
            'questions': questions,
            'answers': answers,
            'comments': comments,
            'games': games,
            'users': users,
        })

    @login_required
    def post(self, request):
        admin_user = get_current_user(request)
        if not is_admin(admin_user):
            raise PermissionDenied

        action = request.POST.get('action')

        if action == 'set_status':
            question = get_object_or_404(Question, pk=request.POST.get('question_id'))
            status = request.POST.get('status')
            if status in ('open', 'solved'):
                question.status = status
                question.save()
                messages.success(request, f'Question marked {status}.')

        elif action == 'delete_question':
            question = get_object_or_404(Question, pk=request.POST.get('question_id'))
            question.delete()
            messages.success(request, 'Question deleted.')

        elif action == 'delete_answer':
            answer = get_object_or_404(Answer, pk=request.POST.get('answer_id'))
            answer.delete()
            messages.success(request, 'Answer deleted.')

        elif action == 'delete_comment':
            comment = get_object_or_404(Comment, pk=request.POST.get('comment_id'))
            comment.delete()
            messages.success(request, 'Comment deleted.')

        elif action == 'delete_game':
            game = get_object_or_404(Game, pk=request.POST.get('game_id'))
            game.delete()
            messages.success(request, 'Game deleted.')

        elif action == 'toggle_admin':
            target = get_object_or_404(User, pk=request.POST.get('user_id'))
            if target == admin_user:
                messages.error(request, 'You cannot remove your own admin rights.')
            else:
                existing = Admin.objects.filter(user_id=target).first()
                if existing:
                    existing.delete()
                    messages.success(request, f'Removed admin rights from {target.username}.')
                else:
                    Admin.objects.create(user_id=target, admin_level='moderator')
                    messages.success(request, f'Granted admin rights to {target.username}.')

        elif action == 'set_reputation':
            target = get_object_or_404(User, pk=request.POST.get('user_id'))
            try:
                reputation = int(request.POST.get('reputation', ''))
            except ValueError:
                reputation = -1
            if reputation < 0:
                messages.error(request, 'Reputation must be zero or greater.')
            else:
                RegularUser.objects.update_or_create(user_id=target, defaults={'reputation': reputation})
                messages.success(request, f'Set {target.username}\'s reputation to {reputation}.')

        return redirect('admin_tools')


class UserProfile(View):
    """Public profile: account info plus everything the user has posted."""

    @login_required
    def post(self, request, user_id):
        """Owners (or admins) can delete posts from the profile page."""
        current = get_current_user(request)
        profile_user = get_object_or_404(User, pk=user_id)
        if current != profile_user and not is_admin(current):
            raise PermissionDenied

        action = request.POST.get('action')
        if action == 'delete_question':
            get_object_or_404(Question, pk=request.POST.get('question_id'),
                              author_id=profile_user).delete()
            messages.success(request, 'Question deleted.')
        elif action == 'delete_answer':
            get_object_or_404(Answer, pk=request.POST.get('answer_id'),
                              author_id=profile_user).delete()
            messages.success(request, 'Answer deleted.')
        elif action == 'delete_comment':
            get_object_or_404(Comment, pk=request.POST.get('comment_id'),
                              author_id=profile_user).delete()
            messages.success(request, 'Comment deleted.')

        return redirect('profile', user_id=profile_user.pk)

    def get(self, request, user_id):
        profile_user = get_object_or_404(
            User.objects.prefetch_related('regularuser_set'), pk=user_id)

        regular = RegularUser.objects.filter(user_id=profile_user).first()
        questions = (Question.objects.filter(author_id=profile_user)
                     .select_related('game_id')
                     .annotate(answer_count=Count('answer'))
                     .order_by('-created_at'))
        answers = (Answer.objects.filter(author_id=profile_user)
                   .select_related('question_id', 'question_id__game_id')
                   .order_by('-created_at'))
        comments = (Comment.objects.filter(author_id=profile_user)
                    .select_related('question_id', 'answer_id')
                    .order_by('-created_at'))
        guides = (Guide.objects.filter(author_id=profile_user)
                  .select_related('game_id')
                  .order_by('-created_at'))

        return render(request, 'profile.html', {
            'profile_user': profile_user,
            'reputation': regular.reputation if regular else 0,
            'is_admin': is_admin(profile_user),
            'questions': questions,
            'answers': answers,
            'comments': comments,
            'guides': guides,
        })

class GameRequest(View):
    def get(self, request):
        return render(request, 'request.html', {'form': GameRequestForm()})

    def post(self, request):
        form = GameRequestForm(request.POST)
        if not form.is_valid():
            return render(request, 'request.html', {'form': form})
        newGame = form.save(commit=False)
        if Game.objects.filter(title=newGame.title).exists():
            return render(request, 'request.html', {'form': form,
                                                    'message': "This game has already been requested"})
        newGame.save()
        messages.success(request, 'Game has been added')
        games = Game.objects.annotate(
            question_count=Count('question', distinct=True),
            guide_count=Count('guide', distinct=True),
        ).order_by('title')
        return redirect('games')
