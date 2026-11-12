import os, sys
sys.path.insert(0, os.path.abspath('.'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.test import Client
from apps.usuarios.models import CustomUser

def test_modals():
    client = Client()
    user = CustomUser.objects.filter(is_superuser=True).first()
    if not user:
        user = CustomUser.objects.filter(rol__nombre='ADMINISTRADOR').first()
    client.force_login(user)

    # 1. Verificar Sedes
    resp = client.get('/clinica/sedes/')
    assert resp.status_code == 200, f"Error en sedes: {resp.status_code}"
    html = resp.content.decode('utf-8')
    assert 'id="sedeFormModal"' in html
    assert 'class="modal-dialog modal-dialog-centered modal-lg"' in html
    assert 'mx-3 sm:mx-auto' not in html
    print("✓ Sedes: Modal verificado y libre de clases de desalineación.")

    # 2. Verificar Consultorios
    resp = client.get('/clinica/consultorios/')
    assert resp.status_code == 200, f"Error en consultorios: {resp.status_code}"
    html = resp.content.decode('utf-8')
    assert 'id="consultorioFormModal"' in html
    assert 'class="modal-dialog modal-dialog-centered modal-md"' in html
    assert 'class="modal-dialog modal-dialog-centered modal-lg"' in html
    print("✓ Consultorios: Modales de creación y tipos de sala verificados.")

    # 3. Verificar Roles
    resp = client.get('/usuarios/roles/')
    assert resp.status_code == 200, f"Error en roles: {resp.status_code}"
    html = resp.content.decode('utf-8')
    assert 'id="modalCambiarRol"' in html
    assert 'id="modalResetPass"' in html
    print("✓ Roles: Modales de rol y contraseña verificados.")

    # 4. Verificar CSS Universal en base.css
    with open('static/css/base.css', 'r', encoding='utf-8') as f:
        css = f.read()
    assert '.modal.show' in css
    assert 'justify-content: center !important;' in css
    assert 'align-items: center !important;' in css
    assert 'margin: auto !important;' in css
    assert 'border-radius: 28px !important;' in css
    print("✓ Base CSS: Centrado Universal Flexbox M3 verificado correctamente.")

    print("\nTODAS LAS PRUEBAS DE MODALES PASARON EXITOSAMENTE (100%).")

if __name__ == '__main__':
    test_modals()
