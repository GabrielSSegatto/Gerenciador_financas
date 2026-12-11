from django.urls import path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.permissions import AllowAny

from . import views

urlpatterns = [
    # Documentação interativa da API (Swagger / ReDoc / OpenAPI schema)
    path('schema/', SpectacularAPIView.as_view(permission_classes=[AllowAny]), name='api_schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='api_schema', permission_classes=[AllowAny]), name='api_docs'),
    path('redoc/', SpectacularRedocView.as_view(url_name='api_schema', permission_classes=[AllowAny]), name='api_redoc'),

    # Autenticação e endpoints da API
    path('token/', obtain_auth_token, name='api_token'),
    path('contas/', views.ContaListAPIView.as_view(), name='api_contas'),
    path('categorias/', views.CategoriaListAPIView.as_view(), name='api_categorias'),
    path('transacoes/', views.TransacaoListCreateAPIView.as_view(), name='api_transacoes'),
    path('transacoes/<int:pk>/', views.TransacaoDetailAPIView.as_view(), name='api_transacao_detalhe'),
    path('patrimonio/', views.PatrimonioResumoAPIView.as_view(), name='api_patrimonio'),
    path('carteira/', views.CarteiraResumoAPIView.as_view(), name='api_carteira'),
]
