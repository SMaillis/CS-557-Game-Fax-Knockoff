from django.db.models import Count, F
from django.shortcuts import get_object_or_404, render
from django.views import View

from .models import Game, Guide, Question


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


# Placeholders so every route works; real logic comes with each card
class Questions(View):
    def get(self, request):
        return render(request, 'questions.html')


class Guides(View):
    def get(self, request):
        return render(request, 'guides.html')


class Login(View):
    def get(self, request):
        return render(request, 'login.html')
