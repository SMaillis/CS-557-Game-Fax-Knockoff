"""Fill the database with sample data so every page has something to show.

    python manage.py seed_data          # only runs on an empty database
    python manage.py seed_data --flush  # wipes the site's tables first
"""
import csv
import random
from pathlib import Path

from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.core.management.base import BaseCommand
from django.db import transaction

from ActivityAnswersSite.models import (Admin, Answer, Comment, Game, Guide, Question,
                                        RegularUser, User)

# Fewer iterations than Django's default so hashing 200 test passwords takes a second, not a minute.
# check_password() reads the iteration count from the stored hash, so login still works.
TEST_PASSWORD_ITERATIONS = 10000

USERS_CSV = Path(__file__).resolve().parents[2] / 'fixtures_data' / 'users.csv'

GAMES = [
    ('Elden Ring', 'PC', 2022),
    ('The Legend of Zelda: Tears of the Kingdom', 'Switch', 2023),
    ('Baldur\'s Gate 3', 'PC', 2023),
    ('Minecraft', 'PC', 2011),
    ('Hollow Knight', 'PC', 2017),
    ('Stardew Valley', 'PC', 2016),
    ('Red Dead Redemption 2', 'PS4', 2018),
    ('Hades', 'PC', 2020),
    ('Cyberpunk 2077', 'PC', 2020),
    ('Super Mario Odyssey', 'Switch', 2017),
]

QUESTION_TEMPLATES = [
    'How do I beat the first boss in {game}?',
    'Best starting build for {game}?',
    'Is {game} worth playing in 2026?',
    'Where do I find the hidden area in {game}?',
    'Any tips for a new player in {game}?',
    'How long does it take to finish {game}?',
]

ANSWER_TEMPLATES = [
    'Level up a bit first and learn the attack patterns. It gets a lot easier.',
    'Check the area behind the starting zone, most people miss it.',
    'Honestly yes, the updates fixed most of the launch issues.',
    'Focus on one weapon type early and upgrade it instead of spreading resources.',
    'Took me about 40 hours doing a few side quests.',
]

GUIDE_TEMPLATES = [
    ('Beginner\'s guide to {game}', 'Start by exploring the first area fully before moving on...'),
    ('100% completion checklist for {game}', 'Here is every collectible and where to find it...'),
    ('Best settings and tips for {game}', 'These settings give the best balance of performance and visuals...'),
]


class Command(BaseCommand):
    help = 'Fill the database with sample users, games, questions, answers, comments, and guides.'

    def add_arguments(self, parser):
        parser.add_argument('--flush', action='store_true', help='Delete existing site data first.')

    @transaction.atomic
    def handle(self, *args, **options):
        rng = random.Random(557)  # same data every run

        if options['flush']:
            for model in (Comment, Answer, Guide, Question, Game, Admin, RegularUser, User):
                model.objects.all().delete()
        elif Game.objects.exists() or User.objects.exists():
            self.stdout.write(self.style.WARNING(
                'Database already has data. Run with --flush to wipe it and reseed.'))
            return

        users = self._load_users()
        Admin.objects.bulk_create([Admin(user_id=u, admin_level='moderator') for u in users[:3]])
        RegularUser.objects.bulk_create(
            [RegularUser(user_id=u, reputation=rng.randint(0, 500)) for u in users[3:]])

        # create() one at a time: MySQL's bulk_create doesn't return the new primary keys
        games = [Game.objects.create(title=t, platform=p, release_year=y, views=rng.randint(0, 300))
                 for t, p, y in GAMES]

        questions, answers, comments, guides = 0, 0, 0, 0
        for game in games:
            for template in rng.sample(QUESTION_TEMPLATES, 3):
                question = Question.objects.create(
                    author_id=rng.choice(users), game_id=game,
                    title=template.format(game=game.title),
                    body=f'Asking about {game.title}. Any help is appreciated!',
                    status=rng.choice(['open', 'open', 'solved']),
                    likes=rng.randint(0, 40), dislikes=rng.randint(0, 5), views=rng.randint(0, 200),
                )
                questions += 1
                for i in range(rng.randint(0, 3)):
                    answer = Answer.objects.create(
                        question_id=question, author_id=rng.choice(users),
                        body=rng.choice(ANSWER_TEMPLATES),
                        is_accepted=(question.status == 'solved' and i == 0),
                        likes=rng.randint(0, 25), dislikes=rng.randint(0, 3),
                    )
                    answers += 1
                    if rng.random() < 0.4:
                        Comment.objects.create(author_id=rng.choice(users), answer_id=answer,
                                               body='Thanks, this worked for me!')
                        comments += 1
                if rng.random() < 0.3:
                    Comment.objects.create(author_id=rng.choice(users), question_id=question,
                                           body='Same question here.')
                    comments += 1

            for title, body in rng.sample(GUIDE_TEMPLATES, 2):
                Guide.objects.create(author_id=rng.choice(users), game_id=game,
                                     title=title.format(game=game.title), body=body,
                                     views=rng.randint(0, 500))
                guides += 1

        self.stdout.write(self.style.SUCCESS(
            f'Seeded {len(users)} users, {len(games)} games, {questions} questions, '
            f'{answers} answers, {comments} comments, {guides} guides.'))

    def _load_users(self):
        hasher = PBKDF2PasswordHasher()
        with open(USERS_CSV, newline='') as f:
            rows = list(csv.DictReader(f, skipinitialspace=True))
        return User.objects.bulk_create([
            User(user_id=int(r['user_id']), username=r['username'], email=r['email'],
                 password=hasher.encode(r['password'], hasher.salt(), TEST_PASSWORD_ITERATIONS))
            for r in rows
        ])
