import re
from django import forms
from django.core.exceptions import ValidationError
from .models import Persona

class PersonaForm(forms.ModelForm):
    class Meta:
        model = Persona
        fields = ['nombres', 'apellido_paterno', 'apellido_materno', 'ci', 'fecha_nacimiento', 'genero']
        widgets = {
            'nombres': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Juan Carlos',
                'required': True,
                'minlength': '2',
                'maxlength': '100',
                'pattern': '[A-Za-zÁÉÍÓÚáéíóúÑñ\\s]+',
                'title': 'El nombre solo debe contener letras y espacios. Sin números ni símbolos.'
            }),
            'apellido_paterno': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Pérez',
                'minlength': '2',
                'maxlength': '100',
                'pattern': '[A-Za-zÁÉÍÓÚáéíóúÑñ\\s]+',
                'title': 'El apellido solo debe contener letras y espacios. Sin números ni símbolos.'
            }),
            'apellido_materno': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Gómez',
                'minlength': '2',
                'maxlength': '100',
                'pattern': '[A-Za-zÁÉÍÓÚáéíóúÑñ\\s]+',
                'title': 'El apellido solo debe contener letras y espacios. Sin números ni símbolos.'
            }),
            'ci': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. 1234567',
                'required': True,
                'minlength': '5',
                'maxlength': '30',
                'pattern': '[0-9A-Za-z\\-]+',
                'title': 'Ingrese un documento de identidad válido (letras, números o guion).'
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
        apellido = self.cleaned_data.get('apellido_paterno')
        if apellido:
            if not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñ\s]+$', apellido):
                raise ValidationError('El apellido paterno solo puede contener letras y espacios, sin números o símbolos.')
        return apellido

    def clean_apellido_materno(self):
        apellido = self.cleaned_data.get('apellido_materno')
        if apellido:
            if not re.match(r'^[A-Za-zÁÉÍÓÚáéíóúÑñ\s]+$', apellido):
                raise ValidationError('El apellido materno solo puede contener letras y espacios, sin números o símbolos.')
        return apellido
