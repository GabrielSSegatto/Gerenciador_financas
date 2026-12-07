from django import forms
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm

class CadastroForm(UserCreationForm):

    # No User padrão do Django o e-mail é opicional, por isso tem que delcarar antes do Meta, pra ele ficar obriatorio
    email = forms.EmailField(
        label="E-mail",
        widget=forms.EmailInput(attrs={'class': 'form-control'}),
    )

    class Meta:
        model = User
        fields = ['username', 'email'] # Como a classse pai "User" é pronta do Django, ela ja vem com a senha, n precisa por no fields
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nome de usuário'}),
        }
        labels = {
            'username': 'Nome de usuário',
        }

    def clean_email(self):
        email = self.cleaned_data['email']

        if User.objects.filter(email__iexact=email).exists(): #O iexact serve pra ignorar letras maiusculas e minisuclas
            raise ValidationError('Já existe uma conta com este e-mail.')

        return email    

    # Isso existe pois como o campo da senha vem do User padrão do Django, ela n passou pela Meta e recebeu a classe 'form-control'
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs['class'] = 'form-control'
        self.fields['password2'].widget.attrs['class'] = 'form-control'