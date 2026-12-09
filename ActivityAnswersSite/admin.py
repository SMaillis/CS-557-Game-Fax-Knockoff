from django.contrib import admin

from .models import Admin, Answer, Comment, Game, Guide, Question, RegularUser, User


@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    list_display = ('game_id', 'title', 'platform', 'release_year', 'views')
    search_fields = ('title', 'platform')


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('question_id', 'title', 'game_id', 'author_id', 'status', 'created_at')
    list_filter = ('status', 'game_id')
    search_fields = ('title', 'body')


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('user_id', 'username', 'email', 'created_at')
    search_fields = ('username', 'email')


admin.site.register([Admin, RegularUser, Answer, Comment, Guide])
