from django.urls import re_path
from .consumers import SalaEsperaConsumer

websocket_urlpatterns = [
    re_path(r'^ws/clinica/sala-espera/(?P<sede_id>\d+|all)/$', SalaEsperaConsumer.as_asgi()),
]
