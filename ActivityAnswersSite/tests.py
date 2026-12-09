from django.test import TestCase
from django.urls import reverse

from .models import Answer, Comment, Game, Guide, Question, User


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


class QuestionAnswerTests(TestCase):
    def setUp(self):
        from django.contrib.auth.hashers import make_password
        self.user = User.objects.create(username='asker', email='a@example.com', password=make_password('pw123'))
        self.game = Game.objects.create(title='Hades', platform='PC', release_year=2020)
        self.question = Question.objects.create(author_id=self.user, game_id=self.game,
                                                title='How do I get the bow?', body='Where is it?', status='open')

    def login(self):
        return self.client.post(reverse('login'), {'username': 'asker', 'password': 'pw123'})

    def test_login_with_correct_and_wrong_password(self):
        bad = self.client.post(reverse('login'), {'username': 'asker', 'password': 'nope'})
        self.assertContains(bad, 'Wrong username or password.')
        self.assertRedirects(self.login(), reverse('home'))
        self.assertContains(self.client.get(reverse('home')), 'Logged in as asker')

    def test_logout(self):
        self.login()
        self.client.post(reverse('logout'))
        self.assertNotContains(self.client.get(reverse('home')), 'Logged in as')

    def test_questions_list_filters(self):
        Question.objects.create(author_id=self.user, game_id=self.game, title='Best weapon?',
                                body='...', status='solved')
        response = self.client.get(reverse('questions'), {'status': 'solved'})
        self.assertContains(response, 'Best weapon?')
        self.assertNotContains(response, 'How do I get the bow?')
        response = self.client.get(reverse('questions'), {'q': 'bow'})
        self.assertContains(response, 'How do I get the bow?')
        self.assertNotContains(response, 'Best weapon?')

    def test_question_detail_counts_views(self):
        response = self.client.get(reverse('question_detail', args=[self.question.pk]))
        self.assertContains(response, 'Where is it?')
        self.question.refresh_from_db()
        self.assertEqual(self.question.views, 1)

    def test_ask_question_requires_login(self):
        response = self.client.get(reverse('ask_question'))
        self.assertRedirects(response, reverse('login') + '?next=%2Fquestions%2Fnew%2F')

    def test_ask_question(self):
        self.login()
        response = self.client.post(reverse('ask_question'),
                                    {'game_id': self.game.pk, 'title': 'Is Hades 2 out?', 'body': 'Asking.'})
        question = Question.objects.get(title='Is Hades 2 out?')
        self.assertRedirects(response, reverse('question_detail', args=[question.pk]))
        self.assertEqual((question.author_id, question.status), (self.user, 'open'))

    def test_post_answer_and_comments(self):
        self.login()
        url = reverse('question_detail', args=[self.question.pk])
        self.client.post(url, {'action': 'answer', 'body': 'Unlock it in the armory.'})
        answer = Answer.objects.get(question_id=self.question)
        self.assertEqual(answer.author_id, self.user)

        self.client.post(url, {'action': 'comment', 'body': 'On the question'})
        self.client.post(url, {'action': 'comment', 'answer_id': answer.pk, 'body': 'On the answer'})
        self.assertEqual(Comment.objects.get(body='On the question').question_id, self.question)
        self.assertEqual(Comment.objects.get(body='On the answer').answer_id, answer)
        self.assertContains(self.client.get(url), 'Unlock it in the armory.')

    def test_answer_requires_login(self):
        url = reverse('question_detail', args=[self.question.pk])
        self.client.post(url, {'action': 'answer', 'body': 'sneaky'})
        self.assertFalse(Answer.objects.exists())

    def test_login_ignores_offsite_next(self):
        response = self.client.post(reverse('login'),
                                    {'username': 'asker', 'password': 'pw123', 'next': 'https://evil.example'})
        self.assertRedirects(response, reverse('home'))
