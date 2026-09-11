from django.urls import path
from . import views

urlpatterns = [
    path('respaldos/', views.panel_respaldos, name='panel_respaldos'),
    path('respaldos/descargar/<int:pk>/', views.descargar_backup, name='descargar_backup'),
    path('respaldos/eliminar/<int:pk>/', views.eliminar_backup, name='eliminar_backup'),
]
