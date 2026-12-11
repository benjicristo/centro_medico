import re
from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone
from .models import (
    CentroMedico, CentroMedicoTelefono, PisoEstablecimiento, Consultorio, ReportHeaderConfig, TipoConsultorio,
    HorarioMedico, HorarioNoDisponible, TicketConfig, CitaMedica,
    Especialidad, MedicoEspecialidad
)
from apps.usuarios.models import CustomUser
from PIL import Image
import io
from django.core.files.base import ContentFile

class CentroMedicoForm(forms.ModelForm):
    telefono = forms.CharField(
        label='Teléfonos de Contacto',
        widget=forms.HiddenInput(),
        required=True,
    )

    class Meta:
        model = CentroMedico
        fields = ['nombre', 'nit', 'direccion', 'email', 'logo', 'latitud', 'longitud', 'numero_pisos', 'total_salas', 'fecha_creacion', 'es_principal', 'activo']
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. Centro Médico Central',
                'required': 'true',
                'minlength': '3',
                'maxlength': '150',
            }),
            'nit': forms.TextInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. 10203040'
            }),
            'direccion': forms.Textarea(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl h-24',
                'placeholder': 'Ej. Av. Hernando Siles #123',
                'required': 'true'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. contacto@centroescobar.com',
                'required': 'true'
            }),
            'latitud': forms.HiddenInput(),
            'longitud': forms.HiddenInput(),
            'fecha_creacion': forms.DateInput(format='%Y-%m-%d', attrs={
                'type': 'date',
                'class': 'form-input w-full px-4 py-3 rounded-xl',
            }),
            'numero_pisos': forms.NumberInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. 1 o 2',
                'min': '1',
                'max': '50',
                'required': 'true'
            }),
            'total_salas': forms.NumberInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. 10',
                'min': '1',
                'max': '200',
                'required': 'true'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['latitud'].localize = False
        self.fields['longitud'].localize = False
        if self.instance and self.instance.pk:
            if 'telefono' not in self.data:
                self.initial['telefono'] = "; ".join(self.instance.telefonos.values_list('numero', flat=True))
            if self.instance.latitud is not None and 'latitud' not in self.data:
                self.initial['latitud'] = f"{self.instance.latitud:.6f}"
            if self.instance.longitud is not None and 'longitud' not in self.data:
                self.initial['longitud'] = f"{self.instance.longitud:.6f}"

    def clean_nombre(self):
        nombre = (self.cleaned_data.get('nombre') or '').strip()
        if nombre:
            if not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñ0-9\s\.\,\-]+$', nombre):
                raise ValidationError("El nombre contiene caracteres especiales no válidos.")
            qs = CentroMedico.objects.filter(nombre__iexact=nombre)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                c = qs.first()
                if c.eliminado:
                    raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
                raise ValidationError(f"Ya existe una sede médica registrada con el nombre '{nombre}'.")
        return nombre

    def clean_nit(self):
        nit = (self.cleaned_data.get('nit') or '').strip()
        if nit:
            qs = CentroMedico.objects.filter(nit__iexact=nit)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                c = qs.first()
                if c.eliminado:
                    raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
                raise ValidationError(f"Ya existe un Centro Médico registrado con el NIT '{nit}'.")
        return nit or None

    def clean_telefono(self):
        telefono = self.cleaned_data.get('telefono')
        if not telefono:
            raise ValidationError("Debe proporcionar al menos un teléfono o celular de contacto.")
        
        numeros = [n.strip() for n in telefono.split(';') if n.strip()]
        if not numeros:
            raise ValidationError("Debe proporcionar al menos un teléfono de contacto.")
            
        for num in numeros:
            if not re.match(r'^\+?[0-9\s]{7,15}$', num):
                raise ValidationError(f"El número '{num}' no es un teléfono válido. Debe contener solo números, espacios y el prefijo + opcional.")
                
        return "; ".join(numeros)

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if email:
            qs = CentroMedico.objects.filter(email__iexact=email)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                c = qs.first()
                if c.eliminado:
                    raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
                raise ValidationError("Este correo electrónico ya está registrado en otro Centro Médico.")
        return email

    def clean_logo(self):
        logo = self.cleaned_data.get('logo')
        if logo:
            if logo.size > 2 * 1024 * 1024:
                raise ValidationError("El tamaño del logotipo no debe superar los 2MB.")
                
            name_lower = logo.name.lower()
            if not (name_lower.endswith('.png') or name_lower.endswith('.webp')):
                raise ValidationError("Solo se aceptan logotipos en formato PNG o WebP.")
            
            try:
                img = Image.open(logo)
                has_alpha = False
                if img.mode in ('RGBA', 'LA'):
                    has_alpha = True
                elif 'transparency' in img.info:
                    has_alpha = True
                else:
                    if img.mode == 'P':
                        transparency = img.info.get('transparency')
                        if transparency is not None:
                            has_alpha = True
                    elif img.mode == 'RGBA':
                        has_alpha = True
                        
                if not has_alpha:
                    raise ValidationError("El logotipo corporativo debe tener fondo transparente (canal Alpha).")
                    
            except ValidationError as ve:
                raise ve
            except Exception as e:
                raise ValidationError(f"Error al procesar la imagen: {str(e)}")
        return logo

    def clean_numero_pisos(self):
        pisos = self.cleaned_data.get('numero_pisos')
        # Si el usuario mandó 0 (indicando que no tiene pisos superiores, o solo PB), se normaliza a 1 nivel total
        if pisos is None or pisos < 1:
            pisos = 1
        return pisos

    def clean_fecha_creacion(self):
        fecha = self.cleaned_data.get('fecha_creacion')
        if fecha and fecha > timezone.localdate():
            raise ValidationError("La fecha de creación o fundación no puede ser una fecha futura.")
        return fecha

    def clean_total_salas(self):
        total = self.cleaned_data.get('total_salas')
        if not total or total < 1:
            total = 1
        if self.instance and self.instance.pk:
            salas_actuales = self.instance.consultorios.filter(eliminado=False).count()
            if total < salas_actuales:
                raise ValidationError(
                    f"No puede establecer una capacidad de {total} salas porque ya existen {salas_actuales} salas registradas en esta sede. "
                    f"Elimine salas existentes si desea reducir la capacidad total."
                )
        return total

    def save(self, commit=True):
        instance = super().save(commit=False)
        logo = self.cleaned_data.get('logo')
        
        if logo and hasattr(logo, 'file'):
            try:
                img = Image.open(logo)
                max_width = 500
                if img.width > max_width:
                    ratio = max_width / float(img.width)
                    new_height = int(float(img.height) * ratio)
                    img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
                
                output = io.BytesIO()
                img.save(output, format='WEBP', quality=85)
                output.seek(0)
                
                logo.close()
                new_name = f"{instance.nombre.replace(' ', '_')}_logo.webp"
                instance.logo.save(new_name, ContentFile(output.read()), save=False)
                
            except Exception as e:
                pass
                
        if commit:
            instance.save()
            numeros = [n.strip() for n in (self.cleaned_data.get('telefono') or '').split(';') if n.strip()]
            instance.telefonos.all().delete()
            CentroMedicoTelefono.objects.bulk_create([
                CentroMedicoTelefono(
                    centro_medico=instance,
                    numero=num,
                    tipo=CentroMedicoTelefono.Tipos.PRINCIPAL if idx == 0 else CentroMedicoTelefono.Tipos.SECUNDARIO,
                    es_principal=(idx == 0),
                )
                for idx, num in enumerate(numeros)
            ])
        return instance


class ReportHeaderConfigForm(forms.ModelForm):
    class Meta:
        model = ReportHeaderConfig
        fields = ['centro_medico', 'titulo', 'subtitulo', 'mostrar_logo', 'mostrar_sede', 'mostrar_fecha', 'usar_color_tema']
        widgets = {
            'centro_medico': forms.Select(attrs={'class': 'form-select m3-input w-full'}),
            'titulo': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. CENTRO MÉDICO'}),
            'subtitulo': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Gestión de Salud Integral de Excelencia'}),
            'mostrar_logo': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_sede': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_fecha': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'usar_color_tema': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'centro_medico' in self.fields:
            from django.db.models import Q
            qs = CentroMedico.objects.filter(eliminado=False)
            if self.instance and self.instance.pk and self.instance.centro_medico_id:
                qs = qs.filter(Q(report_config__isnull=True) | Q(pk=self.instance.centro_medico_id))
            else:
                qs = qs.filter(report_config__isnull=True)
            self.fields['centro_medico'].queryset = qs

    def clean_titulo(self):
        titulo = self.cleaned_data.get('titulo')
        if not titulo or not titulo.strip():
            return 'CENTRO MÉDICO'
        return titulo.strip()


class TicketConfigForm(forms.ModelForm):
    """
    Formulario para personalizar el diseño, membrete y datos del ticket térmico impreso.
    """
    class Meta:
        model = TicketConfig
        fields = [
            'centro_medico', 'titulo', 'subtitulo', 'ancho_papel',
            'mostrar_logo', 'mostrar_sede', 'mostrar_nit', 'mostrar_telefono', 'mostrar_direccion',
            'mostrar_fecha_emision', 'mostrar_consultorio', 'mostrar_qr', 'tamanio_qr',
            'mensaje_pie', 'mensaje_promocional'
        ]
        widgets = {
            'centro_medico': forms.Select(attrs={'class': 'form-select m3-input w-full'}),
            'titulo': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. CENTRO MÉDICO ESCÓBAR'}),
            'subtitulo': forms.TextInput(attrs={'class': 'form-control m3-input w-full', 'placeholder': 'Ej. Ficha de Atención Médica'}),
            'ancho_papel': forms.Select(attrs={'class': 'form-select m3-input w-full'}),
            'mostrar_logo': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_sede': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_nit': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_telefono': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_direccion': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_fecha_emision': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_consultorio': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'mostrar_qr': forms.CheckboxInput(attrs={'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary'}),
            'tamanio_qr': forms.NumberInput(attrs={'class': 'form-control m3-input w-full', 'min': 80, 'max': 240, 'step': 10}),
            'mensaje_pie': forms.Textarea(attrs={'class': 'form-control m3-input w-full', 'rows': 3, 'placeholder': 'Ej. Presentarse 15 minutos antes...'}),
            'mensaje_promocional': forms.Textarea(attrs={'class': 'form-control m3-input w-full', 'rows': 2, 'placeholder': 'Ej. Campaña de vacunación este sábado...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'centro_medico' in self.fields:
            from django.db.models import Q
            qs = CentroMedico.objects.filter(eliminado=False)
            if self.instance and self.instance.pk and self.instance.centro_medico_id:
                qs = qs.filter(Q(ticket_config__isnull=True) | Q(pk=self.instance.centro_medico_id))
            else:
                qs = qs.filter(ticket_config__isnull=True)
            self.fields['centro_medico'].queryset = qs

    def clean_titulo(self):
        titulo = self.cleaned_data.get('titulo')
        if not titulo or not titulo.strip():
            return 'CENTRO MÉDICO ESCÓBAR'
        return titulo.strip()



class TipoConsultorioForm(forms.ModelForm):
    """
    Formulario para que el administrador cree o modifique los tipos de salas y consultorios.
    """
    class Meta:
        model = TipoConsultorio
        fields = ['nombre', 'descripcion', 'activo']
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. Consultorio Médico, Quirófano, Sala de Espera...',
                'required': 'true',
                'minlength': '2',
                'maxlength': '100',
            }),
            'descripcion': forms.TextInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Opcional. Breve detalle o uso de este tipo de sala',
                'maxlength': '255',
            }),
            'activo': forms.CheckboxInput(attrs={
                'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary',
            }),
        }

    def __init__(self, *args, centro_medico=None, **kwargs):
        self.centro_medico = centro_medico
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and not self.centro_medico:
            self.centro_medico = self.instance.centro_medico

    def clean_nombre(self):
        nombre = self.cleaned_data.get('nombre', '').strip()
        if not nombre:
            raise ValidationError("El nombre del tipo de espacio es obligatorio.")
        if not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñ0-9\s\.\,\-\/#]+$', nombre):
            raise ValidationError("El nombre contiene caracteres no válidos.")
        if self.centro_medico:
            qs = TipoConsultorio.objects.filter(centro_medico=self.centro_medico, nombre__iexact=nombre)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                tc = qs.first()
                if tc.eliminado:
                    raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
                raise ValidationError(f"Ya existe un tipo de sala con el nombre '{nombre}' en esta sede médica.")
        return nombre


class ConsultorioForm(forms.ModelForm):
    """
    Formulario OOP para la creación y edición de consultorios y salas de atención.
    Modela el espacio físico por su nombre, piso, uso operativo y equipamiento.
    """
    class Meta:
        model = Consultorio
        fields = ['nombre', 'piso', 'posicion', 'uso_sala', 'uso_personalizado', 'equipamiento', 'tipo', 'activo']
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. Consultorio 101, Triaje PB, Sala de Ecografía...',
                'required': 'true',
                'minlength': '2',
                'maxlength': '100',
            }),
            'piso': forms.NumberInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. 1',
                'min': '0',
                'max': '99',
                'required': 'true',
            }),
            'posicion': forms.HiddenInput(),
            'uso_sala': forms.Select(attrs={
                'class': 'form-select w-full px-4 py-3 rounded-xl font-semibold',
            }),
            'uso_personalizado': forms.TextInput(attrs={
                'class': 'form-input w-full px-4 py-2.5 rounded-xl text-xs',
                'placeholder': 'Especifica el uso (ej. Farmacia, Fisioterapia, Archivo...)',
                'maxlength': '80',
            }),
            'equipamiento': forms.TextInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Opcional. Ej. Camilla, tensiómetro, computadora, ecógrafo...',
                'maxlength': '255',
            }),
            'tipo': forms.Select(attrs={
                'class': 'form-select w-full px-4 py-3 rounded-xl',
            }),
            'activo': forms.CheckboxInput(attrs={
                'class': 'form-checkbox h-5 w-5 text-primary rounded border-slate-300 focus:ring-primary',
            }),
        }

    def __init__(self, *args, centro_medico=None, **kwargs):
        self.centro_medico = centro_medico
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and not self.centro_medico:
            self.centro_medico = self.instance.centro_medico

        self.fields['posicion'].required = False
        self.fields['uso_sala'].required = False
        self.fields['uso_personalizado'].required = False
        self.fields['equipamiento'].required = False
        self.fields['tipo'].required = False

        # Configuración guiada del selector de pisos según los niveles habilitados en PisoEstablecimiento
        if self.centro_medico:
            pisos_hab = list(
                PisoEstablecimiento.objects.filter(
                    centro_medico=self.centro_medico,
                    habilitado=True,
                ).order_by('numero_piso')
            )
            if pisos_hab:
                usadas_map = {}
                for c in self.centro_medico.consultorios.filter(eliminado=False):
                    if self.instance and self.instance.pk and c.pk == self.instance.pk:
                        continue
                    usadas_map[c.piso] = usadas_map.get(c.piso, 0) + 1
                piso_choices = [
                    (p.numero_piso, f"{p.nombre} ({usadas_map.get(p.numero_piso, 0)}/{p.cantidad_salas} salas)")
                    for p in pisos_hab
                ]
                initial_piso = pisos_hab[0].numero_piso
            else:
                num_pisos = getattr(self.centro_medico, 'numero_pisos', 1) or 1
                piso_choices = [(0, 'Planta Baja (PB)')]
                for p in range(1, num_pisos):
                    piso_choices.append((p, f'Piso {p}'))
                initial_piso = 0

            # Si el consultorio a editar posee un piso histórico fuera del rango, incluirlo
            if self.instance and self.instance.pk and self.instance.piso is not None:
                inst_piso = self.instance.piso
                if inst_piso not in [c[0] for c in piso_choices]:
                    label_hist = 'Planta Baja (PB)' if inst_piso == 0 else f'Piso {inst_piso}'
                    piso_choices.append((inst_piso, label_hist))
                    piso_choices.sort(key=lambda x: x[0])

            self.fields['piso'] = forms.TypedChoiceField(
                choices=piso_choices,
                coerce=int,
                widget=forms.Select(attrs={
                    'class': 'form-select w-full px-4 py-3 rounded-xl font-semibold',
                    'required': 'true',
                }),
                initial=initial_piso,
                label='Piso / Planta'
            )

            # Mantener compatibilidad opcional con TipoConsultorio
            tipo_q = Q(centro_medico=self.centro_medico, activo=True, eliminado=False)
            if self.instance and self.instance.pk and self.instance.tipo_id:
                tipo_q = tipo_q | Q(pk=self.instance.tipo_id, centro_medico=self.centro_medico)
            self.fields['tipo'].queryset = TipoConsultorio.objects.filter(tipo_q).order_by('nombre')
            self.fields['tipo'].empty_label = "-- Sin categoría adicional --"

    def clean_posicion(self):
        val = self.cleaned_data.get('posicion')
        if val is None or val < 1:
            return None
        return val

    def clean_uso_sala(self):
        return self.cleaned_data.get('uso_sala') or Consultorio.Usos.CONSULTA

    def clean_equipamiento(self):
        val = (self.cleaned_data.get('equipamiento') or '').strip()
        return val or None

    def clean(self):
        cleaned_data = super().clean()
        if not self.centro_medico:
            return cleaned_data

        piso_sel = cleaned_data.get('piso')
        pisos_cfg_qs = PisoEstablecimiento.objects.filter(centro_medico=self.centro_medico)

        if pisos_cfg_qs.exists() and piso_sel is not None:
            piso_cfg = pisos_cfg_qs.filter(numero_piso=piso_sel, habilitado=True).first()
            if not piso_cfg:
                nombre_p = 'Planta Baja' if piso_sel == 0 else f'Piso {piso_sel}'
                raise ValidationError(
                    f"{nombre_p} no está habilitado para '{self.centro_medico.nombre}'. "
                    f"Habilite el nivel en Sedes y Clínicas para registrar salas allí."
                )
            qs_piso = self.centro_medico.consultorios.filter(eliminado=False, piso=piso_sel)
            if self.instance and self.instance.pk:
                qs_piso = qs_piso.exclude(pk=self.instance.pk)
            actuales_piso = qs_piso.count()
            if actuales_piso >= piso_cfg.cantidad_salas:
                raise ValidationError(
                    f"{piso_cfg.nombre} ya alcanzó su capacidad configurada ({actuales_piso} de {piso_cfg.cantidad_salas} salas). "
                    f"Amplíe la cantidad de habitaciones en Sedes y Clínicas si habilitó más espacios."
                )
        elif not (self.instance and self.instance.pk):
            limite = getattr(self.centro_medico, 'total_salas', 10) or 10
            actuales = self.centro_medico.consultorios.filter(eliminado=False).count()
            if actuales >= limite:
                raise ValidationError(
                    f"Esta sede ya alcanzó su capacidad física total planificada ({actuales} de {limite} salas registradas). "
                    f"Si el establecimiento cuenta con más espacios físicos, aumente la capacidad de salas en la sección de Centros Médicos."
                )
        return cleaned_data


    def clean_nombre(self):
        nombre = self.cleaned_data.get('nombre', '').strip()
        if not nombre:
            raise ValidationError("El nombre o número de sala es obligatorio.")
        
        # Validar caracteres permitidos
        if not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñ0-9\s\.\,\-\/#]+$', nombre):
            raise ValidationError("El nombre contiene caracteres especiales no válidos.")

        # Validación de duplicados para el mismo centro médico
        if self.centro_medico:
            qs = Consultorio.objects.filter(centro_medico=self.centro_medico, nombre__iexact=nombre)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                c = qs.first()
                if c.eliminado:
                    raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
                raise ValidationError(f"Ya existe un consultorio o sala con el nombre '{nombre}' en esta sede médica.")
        return nombre

    def clean_piso(self):
        piso = self.cleaned_data.get('piso')
        if piso is None:
            return 0
        if self.centro_medico:
            # Si se está editando y el consultorio conserva su piso anterior histórico, permitirlo
            if self.instance and self.instance.pk and self.instance.piso == piso:
                return piso
            pisos_cfg = PisoEstablecimiento.objects.filter(centro_medico=self.centro_medico)
            if pisos_cfg.exists():
                if not pisos_cfg.filter(numero_piso=piso, habilitado=True).exists():
                    nombre_p = 'Planta Baja' if piso == 0 else f'Piso {piso}'
                    raise ValidationError(
                        f"{nombre_p} no está habilitado para este establecimiento."
                    )
                return piso

            num_pisos = getattr(self.centro_medico, 'numero_pisos', 1) or 1
            limite_max = max(0, num_pisos - 1)
            if piso < 0 or piso > limite_max:
                raise ValidationError(
                    f"El nivel seleccionado no corresponde a este establecimiento (dispone de {num_pisos} nivel(es): desde Planta Baja hasta Piso {limite_max})."
                )
        return piso


class HorarioMedicoForm(forms.ModelForm):
    """
    Formulario para la definición y edición de turnos semanales recurrentes de médicos.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'consultorio' in self.fields:
            self.fields['consultorio'].queryset = Consultorio.objects.filter(activo=True, eliminado=False)

    class Meta:
        model = HorarioMedico
        fields = ['medico', 'consultorio', 'dia_semana', 'hora_inicio', 'hora_fin', 'duracion_consulta', 'tipo_atencion', 'color', 'nota', 'activo']
        widgets = {
            'medico': forms.HiddenInput(),
            'consultorio': forms.Select(attrs={
                'class': 'form-select w-full px-4 py-2.5 rounded-xl font-bold text-xs',
            }),
            'color': forms.TextInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'type': 'color',
            }),
            'dia_semana': forms.Select(attrs={
                'class': 'form-select w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'required': 'true',
            }),
            'hora_inicio': forms.TimeInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'type': 'time',
                'required': 'true',
            }),
            'hora_fin': forms.TimeInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'type': 'time',
                'required': 'true',
            }),
            'duracion_consulta': forms.NumberInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'min': '5',
                'max': '240',
                'required': 'true',
            }),
            'tipo_atencion': forms.TextInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'placeholder': 'Ej. Consulta General, Consulta Especializada',
                'required': 'true',
                'maxlength': '100',
            }),
            'nota': forms.Textarea(attrs={
                'class': 'form-control w-full px-4 py-2 rounded-xl text-xs font-medium h-20 resize-none',
                'placeholder': 'Observaciones, consultorio o sala asignada...',
            }),
            'activo': forms.CheckboxInput(attrs={
                'class': 'form-checkbox h-4 w-4 text-primary rounded border-slate-300 focus:ring-primary',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        medico = cleaned_data.get('medico')
        dia_semana = cleaned_data.get('dia_semana')
        hora_inicio = cleaned_data.get('hora_inicio')
        hora_fin = cleaned_data.get('hora_fin')
        activo = cleaned_data.get('activo', True)
        duracion = cleaned_data.get('duracion_consulta')

        if duracion is not None and (duracion < 5 or duracion > 240):
            raise ValidationError("La duración de la consulta debe estar entre 5 y 240 minutos.")

        if hora_inicio and hora_fin:
            if hora_inicio >= hora_fin:
                raise ValidationError("La hora de inicio debe ser estrictamente anterior a la hora de finalización.")

            # Validación de solapamiento de horarios para el mismo médico y día
            if medico and dia_semana is not None and activo:
                overlap_query = HorarioMedico.objects.filter(
                    medico=medico,
                    dia_semana=dia_semana,
                    activo=True
                )
                if self.instance and self.instance.pk:
                    overlap_query = overlap_query.exclude(pk=self.instance.pk)

                conflicto = overlap_query.filter(
                    hora_inicio__lt=hora_fin,
                    hora_fin__gt=hora_inicio
                ).first()
                if conflicto:
                    dia_nombre = dict(HorarioMedico.DIAS_SEMANA).get(dia_semana, 'el día')
                    raise ValidationError(
                        f"Existe un conflicto de horario para el {dia_nombre}. Este médico ya tiene asignado el turno de {conflicto.hora_inicio.strftime('%H:%M')} a {conflicto.hora_fin.strftime('%H:%M')}."
                    )

        return cleaned_data



class HorarioNoDisponibleForm(forms.ModelForm):
    """
    Formulario para registrar ausencias, permisos o bloqueos específicos en fechas concretas.
    """
    class Meta:
        model = HorarioNoDisponible
        fields = ['medico', 'fecha', 'hora_inicio', 'hora_fin', 'motivo']
        widgets = {
            'medico': forms.HiddenInput(),
            'fecha': forms.DateInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'type': 'date',
                'required': 'true',
            }),
            'hora_inicio': forms.TimeInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'type': 'time',
            }),
            'hora_fin': forms.TimeInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'type': 'time',
            }),
            'motivo': forms.TextInput(attrs={
                'class': 'form-control w-full px-4 py-2.5 rounded-xl font-bold text-xs',
                'placeholder': 'Ej. Vacaciones, Congreso Médico, Permiso Personal',
                'required': 'true',
                'maxlength': '255',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        hora_inicio = cleaned_data.get('hora_inicio')
        hora_fin = cleaned_data.get('hora_fin')
        motivo = (cleaned_data.get('motivo') or '').strip()

        if not motivo:
            raise ValidationError("Debe especificar un motivo para el bloqueo o ausencia.")
        cleaned_data['motivo'] = motivo

        if hora_inicio and hora_fin:
            if hora_inicio >= hora_fin:
                raise ValidationError("La hora de inicio debe ser anterior a la hora de fin.")
        elif (hora_inicio and not hora_fin) or (not hora_inicio and hora_fin):
            raise ValidationError("Debe ingresar tanto la hora de inicio como la de fin, o dejarlas ambas vacías para bloquear el día completo.")

        return cleaned_data


class EspecialidadForm(forms.ModelForm):
    """
    Formulario para la creación y edición de Especialidades Médicas.
    """
    icono = forms.CharField(
        required=False,
        initial='fa-solid fa-stethoscope',
        widget=forms.TextInput(attrs={
            'class': 'form-control m3-input text-xs w-full',
            'id': 'input-icono-especialidad',
            'placeholder': 'fa-solid fa-stethoscope'
        })
    )
    color = forms.CharField(
        required=False,
        initial='#059669',
        widget=forms.TextInput(attrs={
            'class': 'form-control m3-input text-xs w-full p-1 h-9',
            'id': 'input-color-especialidad',
            'type': 'color'
        })
    )

    class Meta:
        model = Especialidad
        fields = ['nombre', 'codigo', 'descripcion', 'icono', 'color', 'activo']
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control m3-input text-xs w-full',
                'placeholder': 'Ej. Pediatría, Cardiología, Traumatología...',
                'required': 'true'
            }),
            'codigo': forms.TextInput(attrs={
                'class': 'form-control m3-input text-xs w-full',
                'placeholder': 'Ej. PED, CARD, TRAUM (Opcional)'
            }),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control m3-input text-xs w-full',
                'rows': 3,
                'placeholder': 'Describa el alcance de la atención médica de esta especialidad...'
            }),
            'activo': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            })
        }

    def clean_nombre(self):
        nombre = (self.cleaned_data.get('nombre') or '').strip()
        if not nombre:
            raise ValidationError('El nombre de la especialidad es obligatorio.')
        
        # Validar duplicados excluyendo la instancia actual
        qs = Especialidad.objects.filter(nombre__iexact=nombre)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            esp = qs.first()
            if esp.eliminado:
                raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
            raise ValidationError(f"Ya existe una especialidad registrada con el nombre '{nombre}'.")
        return nombre

    def clean_codigo(self):
        codigo = (self.cleaned_data.get('codigo') or '').strip().upper()
        if codigo:
            qs = Especialidad.objects.filter(codigo__iexact=codigo)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                esp = qs.first()
                if esp.eliminado:
                    raise ValidationError("Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.")
                raise ValidationError(f"Ya existe una especialidad registrada con el código '{codigo}'.")
        return codigo or None

    def clean_icono(self):
        icono = (self.cleaned_data.get('icono') or '').strip()
        if not icono:
            if self.instance and self.instance.pk and self.instance.icono:
                return self.instance.icono
            # Sugerir icono clínico según el nombre de la especialidad
            nombre = (self.cleaned_data.get('nombre') or '').lower()
            if any(k in nombre for k in ['pediatr', 'niñ', 'infant']):
                return 'fa-solid fa-baby'
            elif any(k in nombre for k in ['cardio', 'coraz']):
                return 'fa-solid fa-heart-pulse'
            elif any(k in nombre for k in ['gineco', 'obstet', 'mujer']):
                return 'fa-solid fa-person-pregnant'
            elif any(k in nombre for k in ['trauma', 'hueso', 'ortop']):
                return 'fa-solid fa-bone'
            elif any(k in nombre for k in ['oftal', 'ojo', 'vista']):
                return 'fa-solid fa-eye'
            elif any(k in nombre for k in ['odont', 'dent']):
                return 'fa-solid fa-tooth'
            elif any(k in nombre for k in ['neuro', 'cerebr']):
                return 'fa-solid fa-brain'
            elif any(k in nombre for k in ['pulm', 'neumo']):
                return 'fa-solid fa-lungs'
            return 'fa-solid fa-stethoscope'
        return icono

    def clean_color(self):
        color = (self.cleaned_data.get('color') or '').strip()
        if not color:
            if self.instance and self.instance.pk and self.instance.color:
                return self.instance.color
            return '#059669'
        return color





