import re
from django import forms
from django.core.exceptions import ValidationError
from .models import Persona, CustomUser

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
            'id': 'password-input',
            'autocomplete': 'new-password'
        })
    )
    confirm_password = forms.CharField(
        label='Confirmar Contraseña',
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': '••••••••',
            'id': 'confirm-password-input',
            'autocomplete': 'new-password'
        })
    )
    role = forms.ChoiceField(
        label='Rol en la Clínica',
        choices=[
            (CustomUser.Roles.ADMIN, 'Administrador del Sistema'),
            (CustomUser.Roles.MEDICO, 'Médico Especialista'),
            (CustomUser.Roles.RECEPCIONISTA, 'Recepcionista'),
            (CustomUser.Roles.ENFERMERIA, 'Enfermería'),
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and getattr(self.instance, 'pk', None):
            if self.instance.fecha_nacimiento:
                self.initial['fecha_nacimiento'] = self.instance.fecha_nacimiento.strftime('%Y-%m-%d')
            user = getattr(self.instance, 'user', None)
            if user:
                self.initial.setdefault('email', user.email)
                self.initial.setdefault('role', user.role)
                # Si el rol asignado al usuario no está en las opciones iniciales, incluirlo dinámicamente
                opciones_roles = [opt[0] for opt in self.fields['role'].choices]
                if user.role not in opciones_roles:
                    self.fields['role'].choices = list(self.fields['role'].choices) + [(user.role, user.get_role_display())]

    def clean_nombres(self):
        nombres = (self.cleaned_data.get('nombres') or '').strip()
        if not nombres:
            raise ValidationError('Los nombres son obligatorios.')
        if not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñÜü\s\.\'\-]+$', nombres):
            raise ValidationError('Los nombres solo pueden contener letras, espacios y caracteres de puntuación válidos (sin números).')
        return re.sub(r'\s+', ' ', nombres)

    def clean_apellido_paterno(self):
        pat = (self.cleaned_data.get('apellido_paterno') or '').strip()
        if pat and not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñÜü\s\.\'\-]+$', pat):
            raise ValidationError('El apellido paterno solo puede contener letras y espacios (sin números).')
        return re.sub(r'\s+', ' ', pat) if pat else None

    def clean_apellido_materno(self):
        mat = (self.cleaned_data.get('apellido_materno') or '').strip()
        if mat and not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñÜü\s\.\'\-]+$', mat):
            raise ValidationError('El apellido materno solo puede contener letras y espacios (sin números).')
        return re.sub(r'\s+', ' ', mat) if mat else None

    def clean_numero_documento(self):
        doc = (self.cleaned_data.get('numero_documento') or '').strip()
        if not doc:
            raise ValidationError('El número de documento de identidad es obligatorio.')
        if not re.match(r'^[0-9A-Za-z\-]+$', doc):
            raise ValidationError('El número de documento contiene caracteres no válidos.')
        instance = getattr(self, 'instance', None)
        instance_id = instance.pk if instance and getattr(instance, 'pk', None) else None
        duplicado = Persona.objects.filter(numero_documento=doc)
        if instance_id:
            duplicado = duplicado.exclude(pk=instance_id)
        if duplicado.exists():
            p = duplicado.select_related('user').first()
            if p.user and p.user.eliminado:
                raise ValidationError("Ya existe un registro con este documento en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
            raise ValidationError(f'Ya existe un miembro del personal registrado con este documento: {p.get_nombre_completo()}.')
        return doc

    def clean_telefono_principal(self):
        tel = (self.cleaned_data.get('telefono_principal') or '').strip()
        if tel:
            digitos = re.sub(r'\D', '', tel)
            if not re.match(r'^\+?[0-9\s\-\(\)]{7,20}$', tel) or len(digitos) < 7 or len(digitos) > 15:
                raise ValidationError('El teléfono principal debe contener entre 7 y 15 dígitos numéricos.')
        return tel or None

    def clean_telefono_secundario(self):
        tel = (self.cleaned_data.get('telefono_secundario') or '').strip()
        if tel:
            digitos = re.sub(r'\D', '', tel)
            if not re.match(r'^\+?[0-9\s\-\(\)]{7,20}$', tel) or len(digitos) < 7 or len(digitos) > 15:
                raise ValidationError('El teléfono secundario debe contener entre 7 y 15 dígitos numéricos.')
        return tel or None

    def clean_emergencia_telefono(self):
        tel = (self.cleaned_data.get('emergencia_telefono') or '').strip()
        if tel:
            digitos = re.sub(r'\D', '', tel)
            if not re.match(r'^\+?[0-9\s\-\(\)]{7,20}$', tel) or len(digitos) < 7 or len(digitos) > 15:
                raise ValidationError('El teléfono de contacto de emergencia debe contener entre 7 y 15 dígitos numéricos.')
        return tel or None

    def clean_fecha_nacimiento(self):
        fecha_nac = self.cleaned_data.get('fecha_nacimiento')
        if fecha_nac:
            from datetime import date
            today = date.today()
            if fecha_nac > today:
                raise ValidationError('La fecha de nacimiento no puede ser una fecha futura.')
            
            edad = today.year - fecha_nac.year - ((today.month, today.day) < (fecha_nac.month, fecha_nac.day))
            if edad < 14:
                raise ValidationError(f'El personal de la clínica debe tener al menos 14 años de edad (Edad calculada: {edad} años).')
            if edad > 110:
                raise ValidationError('Por favor ingrese una fecha de nacimiento válida.')
        return fecha_nac

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError('El correo electrónico es obligatorio.')
        instance = getattr(self, 'instance', None)
        user_id = getattr(instance, 'user_id', None)
        if not user_id and instance and hasattr(instance, 'user'):
            try:
                user_id = instance.user.id if instance.user else None
            except Exception:
                user_id = None
        
        duplicado = CustomUser.objects.filter(email=email)
        if user_id:
            duplicado = duplicado.exclude(id=user_id)
        if duplicado.exists():
            u = duplicado.first()
            if u.eliminado:
                raise ValidationError("Ya existe un usuario con este correo en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
            raise ValidationError('Este correo electrónico ya está registrado por otro usuario.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')
        instance = getattr(self, 'instance', None)
        is_edit = bool(instance and getattr(instance, 'pk', None))

        if not is_edit:
            # Nuevo registro: la contraseña es obligatoria
            if not password:
                self.add_error('password', 'La contraseña es obligatoria para nuevos registros.')
            elif len(password) < 6:
                self.add_error('password', 'La contraseña debe tener al menos 6 caracteres.')
            if password and password != confirm_password:
                self.add_error('confirm_password', 'Las contraseñas no coinciden.')
        else:
            # Modo edición: si se llena alguno de los campos de clave, se valida el cambio
            if password or confirm_password:
                if not password:
                    self.add_error('password', 'Ingrese la nueva contraseña de acceso.')
                elif len(password) < 6:
                    self.add_error('password', 'La nueva contraseña debe tener al menos 6 caracteres.')

                if not confirm_password:
                    self.add_error('confirm_password', 'Por favor confirme la nueva contraseña.')
                elif password != confirm_password:
                    self.add_error('confirm_password', 'Las contraseñas no coinciden.')

        return cleaned_data


class PacienteClinicaForm(forms.ModelForm):
    """
    Formulario completo para el registro de pacientes en el sistema médico (Admin y Recepción).
    """
    email = forms.EmailField(
        label='Correo Electrónico (Para envío de Ticket)',
        required=False,
        widget=forms.EmailInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': 'paciente@gmail.com (Opcional)'
        })
    )
    password = forms.CharField(
        label='Contraseña de Acceso al Portal',
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': '••••••••',
            'id': 'password-input-paciente'
        })
    )
    confirm_password = forms.CharField(
        label='Confirmar Contraseña',
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': '••••••••',
            'id': 'confirm-password-input-paciente'
        })
    )

    # Campos 3FN Contacto de Emergencia / Familiar Responsable
    emergencia_nombres = forms.CharField(
        label='Nombres del Familiar / Responsable',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. María Elena'})
    )
    emergencia_apellido_paterno = forms.CharField(
        label='Apellido Paterno Familiar',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Mamani'})
    )
    emergencia_apellido_materno = forms.CharField(
        label='Apellido Materno Familiar',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Flores'})
    )
    emergencia_parentesco = forms.CharField(
        label='Parentesco / Relación',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Madre / Padre / Cónyuge'})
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
            'foto_perfil'
        ]
        widgets = {
            'centro_medico': forms.HiddenInput(attrs={'id': 'id_centro_medico'}),
            'nombres': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Carlos Alberto', 'required': 'true'}),
            'apellido_paterno': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Sandoval'}),
            'apellido_materno': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Durán'}),
            'tipo_documento': forms.Select(attrs={'class': 'form-select m3-input w-full', 'id': 'id_tipo_documento', 'onchange': 'toggleTipoDocumentoFields()'}),
            'numero_documento': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. 8473920', 'required': 'true'}),
            'expedido_pais': forms.HiddenInput(attrs={'id': 'id_expedido_pais'}),
            'complemento_doc': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. 1B (Opcional)'}),
            'fecha_nacimiento': forms.HiddenInput(attrs={'id': 'id_fecha_nacimiento_hidden'}),
            'genero': forms.Select(attrs={'class': 'form-select m3-input w-full'}),
            'departamento_residencia': forms.Select(attrs={'class': 'form-select m3-input w-full', 'id': 'id_departamento_residencia'}, choices=[
                ('', '--- Seleccione Departamento ---'),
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
            'telefono_principal': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. 75993320 (Opcional)'}),
            'telefono_secundario': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. 22849200 (Opcional)'}),
            'direccion_residencia': forms.Textarea(attrs={'class': 'form-control m3-input w-full h-20', 'placeholder': 'Ej. Av. Principal #450 (Opcional)'}),
            'latitud_residencia': forms.HiddenInput(attrs={'id': 'id_latitud_residencia'}),
            'longitud_residencia': forms.HiddenInput(attrs={'id': 'id_longitud_residencia'}),
            'foto_perfil': forms.FileInput(attrs={'class': 'form-control m3-input w-full', 'accept': 'image/png, image/jpeg, image/jpg, image/webp'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and getattr(self.instance, 'pk', None):
            user = getattr(self.instance, 'user', None)
            if user:
                self.initial.setdefault('email', user.email)
            if getattr(self.instance, 'fecha_nacimiento', None):
                self.initial['fecha_nacimiento'] = self.instance.fecha_nacimiento.strftime('%Y-%m-%d')
            if getattr(self.instance, 'centro_medico_id', None):
                self.initial['centro_medico'] = self.instance.centro_medico_id
            self.fields['password'].widget.attrs['placeholder'] = 'Dejar en blanco para mantener la contraseña actual'
            self.fields['confirm_password'].widget.attrs['placeholder'] = 'Dejar en blanco para mantener la contraseña actual'

    def clean_fecha_nacimiento(self):
        fecha_nac = self.cleaned_data.get('fecha_nacimiento')
        if fecha_nac:
            from datetime import date
            if fecha_nac > date.today():
                raise ValidationError('La fecha de nacimiento no puede ser una fecha futura.')
        return fecha_nac

    def clean_numero_documento(self):
        doc = (self.cleaned_data.get('numero_documento') or '').strip()
        instance = getattr(self, 'instance', None)
        instance_id = instance.id if instance and getattr(instance, 'pk', None) else None
        
        # Validar duplicados
        duplicado = Persona.objects.filter(numero_documento=doc)
        if instance_id:
            duplicado = duplicado.exclude(id=instance_id)
        if duplicado.exists():
            p = duplicado.select_related('user').first()
            if p.user and p.user.eliminado:
                raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
            raise ValidationError(f'Ya existe un paciente registrado con este documento: {p.get_nombre_completo()}.')
        return doc

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            return ''
        instance = getattr(self, 'instance', None)
        user_id = instance.user.id if instance and hasattr(instance, 'user') and instance.user else None
        
        duplicado = CustomUser.objects.filter(email=email)
        if user_id:
            duplicado = duplicado.exclude(id=user_id)
        if duplicado.exists():
            u = duplicado.first()
            if u.eliminado:
                raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
            raise ValidationError('Este correo electrónico ya está registrado por otro usuario.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and password != confirm_password:
            self.add_error('confirm_password', 'Las contraseñas no coinciden.')

        return cleaned_data


class PerfilPropioForm(forms.ModelForm):
    """Formulario seguro de autogestión de perfil personal para cualquier rol."""

    emergencia_nombres = forms.CharField(
        label='Nombre del Contacto de Emergencia',
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': 'Ej. María Elena Mamani',
        }),
    )
    emergencia_parentesco = forms.CharField(
        label='Parentesco / Relación',
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': 'Ej. Madre / Padre / Cónyuge',
        }),
    )
    emergencia_telefono = forms.CharField(
        label='Teléfono de Emergencia',
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': 'Ej. 77703729',
        }),
    )
    password_actual = forms.CharField(
        label='Contraseña Actual',
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': 'Solo si desea cambiar su clave',
            'autocomplete': 'current-password',
        }),
    )
    nueva_password = forms.CharField(
        label='Nueva Contraseña',
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': 'Mínimo 6 caracteres',
            'autocomplete': 'new-password',
        }),
    )
    confirmar_password = forms.CharField(
        label='Confirmar Nueva Contraseña',
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control m3-input w-full',
            'placeholder': 'Repita la nueva contraseña',
            'autocomplete': 'new-password',
        }),
    )

    class Meta:
        model = Persona
        fields = [
            'telefono_principal',
            'telefono_secundario',
            'departamento_residencia',
            'direccion_residencia',
            'foto_perfil',
        ]
        widgets = {
            'telefono_principal': forms.TextInput(attrs={
                'class': 'form-control m3-input w-full',
                'placeholder': 'Ej. 75993320',
            }),
            'telefono_secundario': forms.TextInput(attrs={
                'class': 'form-control m3-input w-full',
                'placeholder': 'Ej. 22849200',
            }),
            'departamento_residencia': forms.Select(attrs={
                'class': 'form-select m3-input w-full',
            }, choices=[
                ('', '--- Seleccione Departamento ---'),
                ('LP', 'La Paz'),
                ('CB', 'Cochabamba'),
                ('SC', 'Santa Cruz'),
                ('OR', 'Oruro'),
                ('PT', 'Potosí'),
                ('TJ', 'Tarija'),
                ('CH', 'Chuquisaca'),
                ('BE', 'Beni'),
                ('PA', 'Pando'),
                ('EXTRANJERO', 'Exterior / Extranjero'),
            ]),
            'direccion_residencia': forms.Textarea(attrs={
                'class': 'form-control m3-input w-full',
                'rows': 2,
                'placeholder': 'Zona, calle o avenida y número',
            }),
            'foto_perfil': forms.FileInput(attrs={
                'class': 'form-control m3-input w-full',
                'accept': 'image/png, image/jpeg, image/jpg, image/webp',
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if self.instance and getattr(self.instance, 'pk', None):
            contacto = getattr(self.instance, 'contacto_emergencia', None)
            if contacto:
                self.initial.setdefault('emergencia_nombres', contacto.nombres)
                self.initial.setdefault('emergencia_parentesco', contacto.parentesco)
                self.initial.setdefault('emergencia_telefono', contacto.telefono)

    def clean_foto_perfil(self):
        foto = self.cleaned_data.get('foto_perfil')
        if foto and hasattr(foto, 'size') and foto.size > 5 * 1024 * 1024:
            raise ValidationError('La fotografía no debe superar los 5 MB.')
        return foto

    def clean(self):
        cleaned_data = super().clean()
        password_actual = cleaned_data.get('password_actual') or ''
        nueva_password = cleaned_data.get('nueva_password') or ''
        confirmar_password = cleaned_data.get('confirmar_password') or ''

        if nueva_password or confirmar_password or password_actual:
            if not password_actual:
                self.add_error('password_actual', 'Ingrese su contraseña actual para autorizar el cambio.')
            elif self.user and not self.user.check_password(password_actual):
                self.add_error('password_actual', 'La contraseña actual ingresada es incorrecta.')
            if len(nueva_password) < 6:
                self.add_error('nueva_password', 'La nueva contraseña debe tener al menos 6 caracteres.')
            if nueva_password != confirmar_password:
                self.add_error('confirmar_password', 'Las nuevas contraseñas no coinciden.')

        return cleaned_data

