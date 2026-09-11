import re
from django import forms
from django.core.exceptions import ValidationError
from .models import CentroMedico, ReportHeaderConfig
from PIL import Image
import io
from django.core.files.base import ContentFile

class CentroMedicoForm(forms.ModelForm):
    class Meta:
        model = CentroMedico
        fields = ['nombre', 'nit', 'direccion', 'telefono', 'email', 'logo', 'latitud', 'longitud', 'es_principal', 'activo']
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
            'telefono': forms.HiddenInput(),
            'email': forms.EmailInput(attrs={
                'class': 'form-input w-full px-4 py-3 rounded-xl',
                'placeholder': 'Ej. contacto@centroescobar.com',
                'required': 'true'
            }),
            'latitud': forms.HiddenInput(),
            'longitud': forms.HiddenInput(),
        }

    def clean_nombre(self):
        nombre = self.cleaned_data.get('nombre')
        if nombre:
            if not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñ0-9\s\.\,\-]+$', nombre):
                raise ValidationError("El nombre contiene caracteres especiales no válidos.")
        return nombre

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
