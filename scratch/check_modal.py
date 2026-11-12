import os, sys
sys.path.insert(0, os.path.abspath('.'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.test import Client
from apps.usuarios.models import CustomUser

client = Client()
user = CustomUser.objects.filter(is_superuser=True).first()
if not user:
    user = CustomUser.objects.filter(rol__nombre='ADMINISTRADOR').first()
client.force_login(user)
html = client.get('/clinica/sedes/').content.decode('utf-8')
idx = html.find('sedeFormModal')
while idx != -1:
    print('--- Occurrence ---')
    print(html[idx-40:idx+200])
    idx = html.find('sedeFormModal', idx+1)
