from django.contrib.auth.hashers import check_password, make_password
from django.test import TestCase
from django.urls import reverse

from .models import Admin, Answer, Comment, Game, Guide, Question, RegularUser, User


class PostDeletionTests(TestCase):
    """Authors can delete their own posts; admins can delete anyone's."""

    def setUp(self):
        self.game = Game.objects.create(title='Hades', platform='PC', release_year=2020)
        self.author = User.objects.create(username='author', email='a@example.com',
                                          password=make_password('authorpw1'))
        self.stranger = User.objects.create(username='stranger', email='s@example.com',
                                            password=make_password('strangerpw1'))
        self.boss = User.objects.create(username='boss', email='b@example.com',
                                        password=make_password('boss1pw1'))
        Admin.objects.create(user_id=self.boss, admin_level='superadmin')
        self.question = Question.objects.create(author_id=self.author, game_id=self.game,
                                                title='My question', body='body', status='open')
        self.answer = Answer.objects.create(question_id=self.question, author_id=self.author,
                                            body='authors answer')
        self.stranger_answer = Answer.objects.create(question_id=self.question,
                                                     author_id=self.stranger,
                                                     body='strangers answer')
        self.comment = Comment.objects.create(author_id=self.author, question_id=self.question,
                                              body='my comment')

    def login(self, username, password):
        self.client.post(reverse('login'), {'username': username, 'password': password})

    def question_url(self):
        return reverse('question_detail', args=[self.question.pk])

    # --- on the question page ---

    def test_stranger_cannot_delete_anything(self):
        self.login('stranger', 'strangerpw1')
        self.client.post(self.question_url(), {'action': 'delete_comment', 'comment_id': self.comment.pk})
        self.client.post(self.question_url(), {'action': 'delete_answer', 'answer_id': self.answer.pk})
        self.client.post(self.question_url(), {'action': 'delete_question', 'question_id': self.question.pk})
        self.assertTrue(Question.objects.filter(pk=self.question.pk).exists())
        self.assertTrue(Answer.objects.filter(pk=self.answer.pk).exists())
        self.assertTrue(Comment.objects.filter(pk=self.comment.pk).exists())

    def test_stranger_can_delete_own_answer(self):
        self.login('stranger', 'strangerpw1')
        self.client.post(self.question_url(), {'action': 'delete_answer',
                                               'answer_id': self.stranger_answer.pk})
        self.assertFalse(Answer.objects.filter(pk=self.stranger_answer.pk).exists())

    def test_author_can_delete_own_question_answer_comment(self):
        self.login('author', 'authorpw1')
        self.client.post(self.question_url(), {'action': 'delete_comment', 'comment_id': self.comment.pk})
        self.assertFalse(Comment.objects.filter(pk=self.comment.pk).exists())
        # author cannot delete the stranger's answer
        self.client.post(self.question_url(), {'action': 'delete_answer',
                                               'answer_id': self.stranger_answer.pk})
        self.assertTrue(Answer.objects.filter(pk=self.stranger_answer.pk).exists())
        self.client.post(self.question_url(), {'action': 'delete_answer', 'answer_id': self.answer.pk})
        self.assertFalse(Answer.objects.filter(pk=self.answer.pk).exists())
        self.client.post(self.question_url(), {'action': 'delete_question', 'question_id': self.question.pk})
        self.assertFalse(Question.objects.exists())
        self.assertFalse(Answer.objects.exists())  # cascade

    def test_admin_can_delete_anyones_posts(self):
        self.login('boss', 'boss1pw1')
        self.client.post(self.question_url(), {'action': 'delete_answer', 'answer_id': self.answer.pk})
        self.assertFalse(Answer.objects.filter(pk=self.answer.pk).exists())
        self.client.post(self.question_url(), {'action': 'delete_comment', 'comment_id': self.comment.pk})
        self.assertFalse(Comment.objects.filter(pk=self.comment.pk).exists())
        self.client.post(self.question_url(), {'action': 'delete_question', 'question_id': self.question.pk})
        self.assertFalse(Question.objects.exists())

    def test_deleting_requires_login(self):
        self.client.post(self.question_url(), {'action': 'delete_question', 'question_id': self.question.pk})
        self.assertTrue(Question.objects.exists())

    # --- on the profile page ---

    def test_profile_delete_requires_login(self):
        response = self.client.post(reverse('profile', args=[self.author.pk]),
                                    {'action': 'delete_question', 'question_id': self.question.pk})
        self.assertRedirects(response, reverse('login') + f'?next=%2Fusers%2F{self.author.pk}%2F')

    def test_profile_delete_forbidden_for_stranger(self):
        self.login('stranger', 'strangerpw1')
        response = self.client.post(reverse('profile', args=[self.author.pk]),
                                    {'action': 'delete_question', 'question_id': self.question.pk})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Question.objects.filter(pk=self.question.pk).exists())

    def test_owner_can_delete_from_own_profile(self):
        self.login('author', 'authorpw1')
        response = self.client.post(reverse('profile', args=[self.author.pk]),
                                    {'action': 'delete_comment', 'comment_id': self.comment.pk})
        self.assertRedirects(response, reverse('profile', args=[self.author.pk]))
        self.assertFalse(Comment.objects.filter(pk=self.comment.pk).exists())

    def test_admin_can_delete_from_anyones_profile(self):
        self.login('boss', 'boss1pw1')
        self.client.post(reverse('profile', args=[self.author.pk]),
                         {'action': 'delete_question', 'question_id': self.question.pk})
        self.assertFalse(Question.objects.exists())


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
        response = self.client.get(reverse('home'))
        self.assertEqual(response.context['current_user'], self.user)
        self.assertContains(response, f'href="{reverse("profile", args=[self.user.pk])}"')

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


class AccountTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username='asker', email='a@example.com',
                                        password=make_password('pw123'))
        self.regular = RegularUser.objects.create(user_id=self.user, reputation=10)

    def signup(self, **overrides):
        data = {'username': 'newbie', 'email': 'newbie@example.com',
                'password1': 'password123', 'password2': 'password123'}
        data.update(overrides)
        return self.client.post(reverse('signup'), data)

    # --- signup ---

    def test_signup_creates_user_and_logs_in(self):
        response = self.signup()
        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(username='newbie')
        self.assertTrue(check_password('password123', user.password))
        self.assertEqual(RegularUser.objects.get(user_id=user).reputation, 0)
        self.assertEqual(self.client.session['user_id'], user.pk)

    def test_signup_rejects_duplicate_username_and_email(self):
        response = self.signup(username='asker')
        self.assertContains(response, 'already taken')
        response = self.signup(email='a@example.com')
        self.assertContains(response, 'already exists')
        response = self.signup(email='A@EXAMPLE.COM')  # case-insensitive match
        self.assertContains(response, 'already exists')
        self.assertEqual(User.objects.count(), 1)

    def test_signup_rejects_mismatched_and_short_passwords(self):
        response = self.signup(password2='different1')
        self.assertContains(response, 'do not match')
        response = self.signup(password1='short1', password2='short1')
        self.assertContains(response, 'at least 8 characters')
        self.assertEqual(User.objects.count(), 1)

    def test_signup_page_redirects_logged_in_users(self):
        self.client.post(reverse('login'), {'username': 'asker', 'password': 'pw123'})
        self.assertRedirects(self.client.get(reverse('signup')), reverse('home'))

    # --- account settings ---

    def test_settings_requires_login(self):
        self.assertRedirects(self.client.get(reverse('account_settings')),
                             reverse('login') + '?next=%2Fsettings%2F')

    def test_settings_updates_details(self):
        self.client.post(reverse('login'), {'username': 'asker', 'password': 'pw123'})
        response = self.client.post(reverse('account_settings'),
                                    {'action': 'details', 'username': 'newname', 'email': 'new@example.com'})
        self.assertRedirects(response, reverse('account_settings'))
        self.user.refresh_from_db()
        self.assertEqual((self.user.username, self.user.email), ('newname', 'new@example.com'))

    def test_settings_rejects_taken_username(self):
        User.objects.create(username='other', email='o@example.com', password='x')
        self.client.post(reverse('login'), {'username': 'asker', 'password': 'pw123'})
        response = self.client.post(reverse('account_settings'),
                                    {'action': 'details', 'username': 'other', 'email': 'a@example.com'})
        self.assertContains(response, 'already taken')
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'asker')

    def test_settings_changes_password_only_with_current(self):
        self.client.post(reverse('login'), {'username': 'asker', 'password': 'pw123'})
        response = self.client.post(reverse('account_settings'),
                                    {'action': 'password', 'current_password': 'nope',
                                     'new_password1': 'newpass123', 'new_password2': 'newpass123'})
        self.assertContains(response, 'Wrong current password')
        response = self.client.post(reverse('account_settings'),
                                    {'action': 'password', 'current_password': 'pw123',
                                     'new_password1': 'newpass123', 'new_password2': 'newpass123'})
        self.assertRedirects(response, reverse('account_settings'))
        self.user.refresh_from_db()
        self.assertTrue(check_password('newpass123', self.user.password))

    # --- profile ---

    def test_profile_shows_posts_of_every_kind(self):
        game = Game.objects.create(title='Hades', platform='PC', release_year=2020)
        question = Question.objects.create(author_id=self.user, game_id=game, title='My question?',
                                           body='body', status='open')
        answer = Answer.objects.create(question_id=question, author_id=self.user, body='My answer.')
        Comment.objects.create(author_id=self.user, question_id=question, body='My comment.')
        Guide.objects.create(author_id=self.user, game_id=game, title='My guide', body='...')

        response = self.client.get(reverse('profile', args=[self.user.pk]))
        self.assertEqual(response.status_code, 200)
        for text in ('asker', 'My question?', 'My answer.', 'My comment.', 'My guide', '10 reputation'):
            self.assertContains(response, text)

    def test_profile_shows_empty_state(self):
        response = self.client.get(reverse('profile', args=[self.user.pk]))
        self.assertContains(response, 'No questions yet')
        self.assertContains(response, 'No answers yet')

    def test_profile_404_for_missing_user(self):
        self.assertEqual(self.client.get(reverse('profile', args=[9999])).status_code, 404)

    def test_profile_marks_admins(self):
        Admin.objects.create(user_id=self.user, admin_level='moderator')
        response = self.client.get(reverse('profile', args=[self.user.pk]))
        self.assertContains(response, '(admin)')


class AdminToolsTests(TestCase):
    def setUp(self):
        self.game = Game.objects.create(title='Hades', platform='PC', release_year=2020)
        self.admin = User.objects.create(username='boss', email='boss@example.com',
                                         password=make_password('adminpw1'))
        Admin.objects.create(user_id=self.admin, admin_level='superadmin')
        self.member = User.objects.create(username='member', email='m@example.com',
                                          password=make_password('memberpw1'))
        self.question = Question.objects.create(author_id=self.member, game_id=self.game,
                                                title='Bad question', body='spam', status='open')

    def login_admin(self):
        self.client.post(reverse('login'), {'username': 'boss', 'password': 'adminpw1'})

    # --- access control ---

    def test_admin_tools_requires_login(self):
        self.assertRedirects(self.client.get(reverse('admin_tools')),
                             reverse('login') + '?next=%2Fsettings%2Fadmin%2F')

    def test_admin_tools_forbidden_for_non_admin(self):
        self.client.post(reverse('login'), {'username': 'member', 'password': 'memberpw1'})
        self.assertEqual(self.client.get(reverse('admin_tools')).status_code, 403)
        response = self.client.post(reverse('admin_tools'), {'action': 'delete_question',
                                                             'question_id': self.question.pk})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Question.objects.filter(pk=self.question.pk).exists())

    def test_settings_page_links_admin_tools_only_for_admins(self):
        self.client.post(reverse('login'), {'username': 'member', 'password': 'memberpw1'})
        self.assertNotContains(self.client.get(reverse('account_settings')), reverse('admin_tools'))
        self.login_admin()
        self.assertContains(self.client.get(reverse('account_settings')), reverse('admin_tools'))

    # --- moderation ---

    def test_admin_can_set_question_status(self):
        self.login_admin()
        response = self.client.post(reverse('admin_tools'),
                                    {'action': 'set_status', 'question_id': self.question.pk,
                                     'status': 'solved'})
        self.assertRedirects(response, reverse('admin_tools'))
        self.question.refresh_from_db()
        self.assertEqual(self.question.status, 'solved')

    def test_admin_can_delete_comment_and_answer(self):
        answer = Answer.objects.create(question_id=self.question, author_id=self.admin, body='helpful')
        comment = Comment.objects.create(author_id=self.member, question_id=self.question, body='meh')
        self.login_admin()
        self.client.post(reverse('admin_tools'), {'action': 'delete_comment', 'comment_id': comment.pk})
        self.assertFalse(Comment.objects.filter(pk=comment.pk).exists())
        self.client.post(reverse('admin_tools'), {'action': 'delete_answer', 'answer_id': answer.pk})
        self.assertFalse(Answer.objects.filter(pk=answer.pk).exists())

    def test_admin_deleting_question_removes_its_answers(self):
        Answer.objects.create(question_id=self.question, author_id=self.member, body='old answer')
        self.login_admin()
        self.client.post(reverse('admin_tools'), {'action': 'delete_question',
                                                  'question_id': self.question.pk})
        self.assertFalse(Question.objects.exists())
        self.assertFalse(Answer.objects.exists())

    # --- user management ---

    def test_admin_can_toggle_user_admin(self):
        self.login_admin()
        self.client.post(reverse('admin_tools'), {'action': 'toggle_admin', 'user_id': self.member.pk})
        self.assertTrue(Admin.objects.filter(user_id=self.member).exists())
        self.client.post(reverse('admin_tools'), {'action': 'toggle_admin', 'user_id': self.member.pk})
        self.assertFalse(Admin.objects.filter(user_id=self.member).exists())

    def test_admin_cannot_revoke_own_admin(self):
        self.login_admin()
        self.client.post(reverse('admin_tools'), {'action': 'toggle_admin', 'user_id': self.admin.pk})
        self.assertTrue(Admin.objects.filter(user_id=self.admin).exists())

    def test_admin_can_set_reputation(self):
        self.login_admin()
        self.client.post(reverse('admin_tools'), {'action': 'set_reputation',
                                                  'user_id': self.member.pk, 'reputation': '42'})
        response = self.client.get(reverse('profile', args=[self.member.pk]))
        self.assertContains(response, '42 reputation')

    def test_negative_reputation_rejected(self):
        self.login_admin()
        self.client.post(reverse('admin_tools'), {'action': 'set_reputation',
                                                  'user_id': self.member.pk, 'reputation': '-5'})
        self.assertFalse(RegularUser.objects.filter(user_id=self.member).exists())


class AcceptAndVoteTests(TestCase):
    def setUp(self):
        self.asker = User.objects.create(username='asker', email='a@example.com', password=make_password('pw123'))
        self.helper = User.objects.create(username='helper', email='h@example.com', password=make_password('pw123'))
        self.other = User.objects.create(username='other', email='o@example.com', password=make_password('pw123'))
        self.admin = User.objects.create(username='boss', email='b@example.com', password=make_password('pw123'))
        Admin.objects.create(user_id=self.admin, admin_level='moderator')
        game = Game.objects.create(title='Hades', platform='PC', release_year=2020)
        self.question = Question.objects.create(author_id=self.asker, game_id=game, title='Bow?',
                                                body='Where?', status='open')
        self.answer1 = Answer.objects.create(question_id=self.question, author_id=self.helper, body='Armory')
        self.answer2 = Answer.objects.create(question_id=self.question, author_id=self.other, body='Shop')
        self.url = reverse('question_detail', args=[self.question.pk])

    def login(self, username):
        self.client.post(reverse('login'), {'username': username, 'password': 'pw123'})

    def accept(self, answer):
        return self.client.post(self.url, {'action': 'accept_answer', 'answer_id': answer.pk})

    def vote(self, value, answer=None):
        data = {'action': 'vote', 'value': value}
        if answer:
            data['answer_id'] = answer.pk
        return self.client.post(self.url, data)

    def refresh(self):
        for obj in (self.question, self.answer1, self.answer2):
            obj.refresh_from_db()

    # accepting answers

    def test_asker_accepts_answer_and_question_is_solved(self):
        self.login('asker')
        self.accept(self.answer1)
        self.refresh()
        self.assertTrue(self.answer1.is_accepted)
        self.assertEqual(self.question.status, 'solved')

    def test_accepting_another_answer_switches_it(self):
        self.login('asker')
        self.accept(self.answer1)
        self.accept(self.answer2)
        self.refresh()
        self.assertFalse(self.answer1.is_accepted)
        self.assertTrue(self.answer2.is_accepted)

    def test_unaccept_reopens_question(self):
        self.login('asker')
        self.accept(self.answer1)
        self.accept(self.answer1)
        self.refresh()
        self.assertFalse(self.answer1.is_accepted)
        self.assertEqual(self.question.status, 'open')

    def test_admin_can_accept(self):
        self.login('boss')
        self.accept(self.answer2)
        self.refresh()
        self.assertTrue(self.answer2.is_accepted)

    def test_other_users_cannot_accept(self):
        self.login('other')
        self.accept(self.answer1)
        self.refresh()
        self.assertFalse(self.answer1.is_accepted)
        self.assertEqual(self.question.status, 'open')

    def test_accepted_answer_is_listed_first(self):
        self.login('asker')
        self.accept(self.answer2)
        answers = self.client.get(self.url).context['answers']
        self.assertEqual(answers[0].pk, self.answer2.pk)

    def test_accept_button_only_shown_to_asker_and_admin(self):
        self.login('other')
        self.assertNotContains(self.client.get(self.url), 'Accept answer')
        self.login('asker')
        self.assertContains(self.client.get(self.url), 'Accept answer')

    # likes / dislikes

    def test_like_question_and_answer(self):
        self.login('other')
        self.vote('like')
        self.vote('like', self.answer1)
        self.refresh()
        self.assertEqual(self.question.likes, 1)
        self.assertEqual(self.answer1.likes, 1)

    def test_voting_twice_the_same_way_undoes_it(self):
        self.login('other')
        self.vote('like')
        self.vote('like')
        self.refresh()
        self.assertEqual(self.question.likes, 0)

    def test_switching_vote_moves_the_count(self):
        self.login('other')
        self.vote('like', self.answer1)
        self.vote('dislike', self.answer1)
        self.refresh()
        self.assertEqual((self.answer1.likes, self.answer1.dislikes), (0, 1))

    def test_cannot_vote_on_own_post(self):
        self.login('asker')
        self.vote('like')
        self.refresh()
        self.assertEqual(self.question.likes, 0)

    def test_vote_requires_login(self):
        self.vote('like')
        self.refresh()
        self.assertEqual(self.question.likes, 0)

    def test_invalid_vote_value_ignored(self):
        self.login('other')
        self.vote('superlike')
        self.refresh()
        self.assertEqual((self.question.likes, self.question.dislikes), (0, 0))

    def test_page_shows_liked_state(self):
        self.login('other')
        self.vote('like')
        self.assertContains(self.client.get(self.url), 'Liked')
