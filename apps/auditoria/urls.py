from django.urls import path
from . import views

urlpatterns = [
    path('auditoria/', views.panel_auditoria, name='panel_auditoria'),
    path('auditoria/log/<int:pk>/json/', views.detalle_log_json, name='detalle_log_json'),
]
