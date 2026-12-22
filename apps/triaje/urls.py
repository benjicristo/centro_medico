from django.urls import path
from . import views

urlpatterns = [
    path('triaje/', views.estacion_triaje, name='estacion_triaje'),
    path('triaje/historial/', views.historial_triaje, name='triaje_historial'),
    path('triaje/api/cola/', views.api_cola_triaje, name='api_cola_triaje'),
    path('triaje/api/calendario/', views.api_calendario_triaje, name='api_calendario_triaje'),
    path('triaje/api/evaluar/', views.api_evaluar_triaje, name='api_evaluar_triaje'),
    path('triaje/api/registrar/<str:codigo_cita>/', views.api_registrar_triaje, name='api_registrar_triaje'),
]
