import re
from django import forms
from django.core.exceptions import ValidationError
from .models import Persona, CustomUser

class PersonaForm(forms.ModelForm):
    class Meta:
        model = Persona
        fields = ['nombres', 'apellido_paterno', 'apellido_materno', 'tipo_documento', 'numero_documento', 'expedido_pais', 'complemento_doc', 'fecha_nacimiento', 'genero']
        widgets = {
            'nombres': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Juan Carlos',
                'required': True,
                'minlength': '2',
                'maxlength': '100',
                'pattern': r'[A-Za-zÁÉÍÓÚáéíóúÑñ\s]+',
                'title': 'El nombre solo debe contener letras y espacios.'
            }),
            'apellido_paterno': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Pérez',
                'minlength': '2',
                'maxlength': '100',
                'pattern': r'[A-Za-zÁÉÍÓÚáéíóúÑñ\s]+',
                'title': 'El apellido solo debe contener letras y espacios.'
            }),
            'apellido_materno': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Gómez',
                'minlength': '2',
                'maxlength': '100',
                'pattern': r'[A-Za-zÁÉÍÓÚáéíóúÑñ\s]+',
                'title': 'El apellido solo debe contener letras y espacios.'
            }),
            'tipo_documento': forms.Select(attrs={
                'class': 'form-select',
                'required': True
            }),
            'numero_documento': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. 1234567',
                'required': True,
                'minlength': '5',
                'maxlength': '50',
                'pattern': r'[0-9A-Za-z\-]+',
                'title': 'Ingrese un documento de identidad válido.'
            }),
            'expedido_pais': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. LP o Bolivia'
            }),
            'complemento_doc': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. 1B'
            }),
            'fecha_nacimiento': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
                'required': True
            }),
            'genero': forms.Select(attrs={
                'class': 'form-select',
                'required': True
            }),
        }

    def clean_nombres(self):
        nombres = self.cleaned_data.get('nombres')
        if not nombres:
            raise ValidationError('Los nombres son obligatorios.')
        if not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñ\s]+$', nombres):
            raise ValidationError('Los nombres solo pueden contener letras y espacios, sin números o símbolos.')
        return nombres

    def clean_apellido_paterno(self):
        pat = self.cleaned_data.get('apellido_paterno')
        if pat and not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñ\s]+$', pat):
            raise ValidationError('El apellido paterno solo puede contener letras y espacios, sin números o símbolos.')
        return pat


class PersonalClinicaForm(forms.ModelForm):
    # Campos de CustomUser
    email = forms.EmailField(
        label='Correo Electrónico Corporativo',
        widget=forms.EmailInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': 'ejemplo@centroescobar.com',
            'required': 'true'
        })
    )
    password = forms.CharField(
        label='Contraseña de Acceso',
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': '••••••••',
            'id': 'password-input'
        })
    )
    confirm_password = forms.CharField(
        label='Confirmar Contraseña',
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': '••••••••',
            'id': 'confirm-password-input'
        })
    )
    role = forms.ChoiceField(
        label='Rol en la Clínica',
        choices=[
            (CustomUser.Roles.ADMIN, 'Administrador del Sistema'),
            (CustomUser.Roles.MEDICO, 'Médico Especialista'),
            (CustomUser.Roles.RECEPCIONISTA, 'Recepcionista'),
            (CustomUser.Roles.ENFERMERIA, 'Enfermería'),
            (CustomUser.Roles.FARMACEUTICO, 'Farmacéutico'),
        ],
        widget=forms.Select(attrs={
            'class': 'form-select m3-input w-full',
            'required': 'true'
        })
    )

    # Campos 3FN Contacto de Emergencia
    emergencia_nombres = forms.CharField(
        label='Nombres del Contacto de Emergencia',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. María Elena'})
    )
    emergencia_apellido_paterno = forms.CharField(
        label='Apellido Paterno del Contacto',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Mendoza'})
    )
    emergencia_apellido_materno = forms.CharField(
        label='Apellido Materno del Contacto',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Vargas'})
    )
    emergencia_parentesco = forms.CharField(
        label='Parentesco / Relación',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Esposa / Madre / Hermano'})
    )
    emergencia_telefono = forms.CharField(
        label='Teléfono de Emergencia',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. 77703729'})
    )

    class Meta:
        model = Persona
        fields = [
            'centro_medico',
            'nombres', 'apellido_paterno', 'apellido_materno',
            'tipo_documento', 'numero_documento', 'expedido_pais', 'complemento_doc',
            'fecha_nacimiento', 'genero',
            'departamento_residencia', 'telefono_principal', 'telefono_secundario',
            'direccion_residencia', 'latitud_residencia', 'longitud_residencia',
            'foto_perfil', 'firma_digital'
        ]
        widgets = {
            'centro_medico': forms.Select(attrs={'class': 'form-select m3-input w-full'}),
            'nombres': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Carlos Eduardo', 'required': 'true'}),
            'apellido_paterno': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Mendoza'}),
            'apellido_materno': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Vargas'}),
            'tipo_documento': forms.Select(attrs={'class': 'form-select m3-input w-full', 'id': 'id_tipo_documento', 'onchange': 'toggleTipoDocumentoFields()'}),
            'numero_documento': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. 8473920', 'required': 'true'}),
            'expedido_pais': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. LP o Bolivia'}),
            'complemento_doc': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. 1B (Opcional)'}),
            'fecha_nacimiento': forms.HiddenInput(attrs={'id': 'id_fecha_nacimiento_hidden'}),
            'genero': forms.Select(attrs={'class': 'form-select m3-input w-full'}),
            'departamento_residencia': forms.Select(attrs={'class': 'form-select m3-input w-full', 'id': 'id_departamento_residencia', 'onchange': 'centrarMapaDepartamento()'}, choices=[
                ('LP', 'La Paz (Centro: -16.5000, -68.1500)'),
                ('CB', 'Cochabamba (Centro: -17.3895, -66.1568)'),
                ('SC', 'Santa Cruz (Centro: -17.7833, -63.1821)'),
                ('OR', 'Oruro (Centro: -17.9647, -67.1060)'),
                ('PT', 'Potosí (Centro: -19.5836, -65.7531)'),
                ('TJ', 'Tarija (Centro: -21.5355, -64.7296)'),
                ('CH', 'Chuquisaca / Sucre (Centro: -19.0333, -65.2627)'),
                ('BE', 'Beni / Trinidad (Centro: -14.8333, -64.9000)'),
                ('PA', 'Pando / Cobija (Centro: -11.0267, -68.7692)'),
                ('EXTRANJERO', 'Exterior / Extranjero'),
            ]),
            'telefono_principal': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. +591 75993320 (Opcional)'}),
            'telefono_secundario': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. 22849200 (Opcional)'}),
            'direccion_residencia': forms.Textarea(attrs={'class': 'form-control m3-input w-full h-20', 'placeholder': 'Ej. Av. Panamericana #450, Z. Satélite (Opcional)'}),
            'latitud_residencia': forms.HiddenInput(attrs={'id': 'id_latitud_residencia'}),
            'longitud_residencia': forms.HiddenInput(attrs={'id': 'id_longitud_residencia'}),
            'foto_perfil': forms.FileInput(attrs={'class': 'form-control m3-input w-full', 'accept': 'image/png, image/jpeg, image/jpg, image/webp'}),
            'firma_digital': forms.HiddenInput(attrs={'id': 'id_firma_digital'}),
        }

    def clean_fecha_nacimiento(self):
        fecha_nac = self.cleaned_data.get('fecha_nacimiento')
        if fecha_nac:
            from datetime import date
            today = date.today()
            if fecha_nac > today:
                raise ValidationError('La fecha de nacimiento no puede ser una fecha futura.')
            
            edad = today.year - fecha_nac.year - ((today.month, today.day) < (fecha_nac.month, fecha_nac.day))
            if edad < 14:
                raise ValidationError(f'El personal de la clínica debe tener al menos 14 años de edad (Edad calculada: {edad} años). No se permiten menores o recién nacidos.')
            if edad > 110:
                raise ValidationError('Por favor ingrese una fecha de nacimiento válida.')
        return fecha_nac

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        instance = getattr(self, 'instance', None)
        user_id = instance.user.id if instance and hasattr(instance, 'user') and instance.user else None
        
        if CustomUser.objects.filter(email=email).exclude(id=user_id).exists():
            raise ValidationError('Este correo electrónico ya está registrado por otro usuario.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')
        instance = getattr(self, 'instance', None)

        # Si es un nuevo usuario, password es obligatorio
        if not instance or not getattr(instance, 'pk', None):
            if not password:
                self.add_error('password', 'La contraseña es obligatoria para nuevos registros.')
            elif len(password) < 6:
                self.add_error('password', 'La contraseña debe tener al menos 6 caracteres.')

        if password and password != confirm_password:
            self.add_error('confirm_password', 'Las contraseñas no coinciden.')

        return cleaned_data
