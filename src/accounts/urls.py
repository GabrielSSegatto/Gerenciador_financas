from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    # permitir o fluxo de login
    path('login/', views.login_view, name='login'),
    # permitir o fluxo de logout
    path('logout/', views.logout_view, name='logout'), 
    # permitir o cadastro de um novo usuário
    path('cadastro/', views.register_view, name='cadastro'),
]