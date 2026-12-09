from django.test import TestCase
from django.urls import reverse

from .models import Game, Guide, Question, User


class GameViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username='tester', email='t@example.com', password='x')
        self.elden = Game.objects.create(title='Elden Ring', platform='PC', release_year=2022)
        self.mario = Game.objects.create(title='Super Mario Odyssey', platform='Switch', release_year=2017)
        Question.objects.create(author_id=self.user, game_id=self.elden, title='How to beat Margit?',
                                body='Help', status='open')
        Guide.objects.create(author_id=self.user, game_id=self.elden, title='Beginner guide', body='...')

    def test_games_list_shows_all_games_with_counts(self):
        response = self.client.get(reverse('games'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Elden Ring')
        self.assertContains(response, 'Super Mario Odyssey')
        elden = next(g for g in response.context['games'] if g.pk == self.elden.pk)
        self.assertEqual((elden.question_count, elden.guide_count), (1, 1))

    def test_games_search_filters(self):
        response = self.client.get(reverse('games'), {'q': 'switch'})
        self.assertContains(response, 'Super Mario Odyssey')
        self.assertNotContains(response, 'Elden Ring')

    def test_game_detail_shows_questions_and_guides_and_counts_view(self):
        response = self.client.get(reverse('game_detail', args=[self.elden.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'How to beat Margit?')
        self.assertContains(response, 'Beginner guide')
        self.elden.refresh_from_db()
        self.assertEqual(self.elden.views, 1)

    def test_game_detail_404_for_missing_game(self):
        self.assertEqual(self.client.get(reverse('game_detail', args=[9999])).status_code, 404)

    def test_every_page_loads(self):
        for name in ('home', 'games', 'questions', 'guides', 'login'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
