from django.contrib import admin
from django.urls import path
from ActivityAnswersSite.views import (AskQuestion, GameDetail, Games, Guides, Home, Login, Logout,
                                      QuestionDetail, Questions, AdminPage)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', Home.as_view(), name='home'),
    path('games/', Games.as_view(), name='games'),
    path('games/<int:game_id>/', GameDetail.as_view(), name='game_detail'),
    path('questions/', Questions.as_view(), name='questions'),
    path('questions/new/', AskQuestion.as_view(), name='ask_question'),
    path('questions/<int:question_id>/', QuestionDetail.as_view(), name='question_detail'),
    path('guides/', Guides.as_view(), name='guides'),
    path('login/', Login.as_view(), name='login'),
    path('logout/', Logout.as_view(), name='logout'),
    path('admin-page/', AdminPage.as_view(), name='admin_page'),
]
