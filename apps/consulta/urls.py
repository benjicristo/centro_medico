from django.urls import path
from . import views

urlpatterns = [
    path('consulta/', views.consola_consulta, name='consola_consulta'),
    path('consulta/api/cola/', views.api_cola_consulta, name='api_cola_consulta'),
    path('consulta/atender/<str:codigo_cita>/', views.atender_consulta, name='atender_consulta'),
    path('consulta/api/guardar/<str:codigo_cita>/', views.api_guardar_consulta, name='api_guardar_consulta'),
    path('consulta/receta/<str:codigo_receta>/pdf/', views.receta_pdf_view, name='receta_pdf'),
]
