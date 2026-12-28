"""Inscription et connexion."""
from django import forms
from django.contrib.auth import authenticate, get_user_model, password_validation
from django.utils.translation import gettext_lazy as _

from site_web.antispam import AntiSpamMixin

from ..backends import PARTICIPANT_ROLE
from ..models import ParticipantProfile

User = get_user_model()


class SignupForm(AntiSpamMixin, forms.Form):
    """Création d'un compte participant. Le compte reste inactif jusqu'à la confirmation de l'adresse e-mail."""
    prenom = forms.CharField(label=_("Prénom"), max_length=100)
    nom = forms.CharField(label=_("Nom"), max_length=100)
    email = forms.EmailField(label=_("Adresse e-mail"))
    status = forms.ChoiceField(label=_("Vous êtes"), choices=ParticipantProfile.Status.choices)
    organization = forms.CharField(label=_("Organisation (université, entreprise, institution…)"), max_length=255,
                                   required=False)
    password1 = forms.CharField(label=_("Mot de passe"), strip=False, widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    password2 = forms.CharField(label=_("Confirmez le mot de passe"), strip=False,
                                widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    consent = forms.BooleanField(label=_("J'accepte que mes informations servent à gérer mon compte et mes inscriptions aux formations."),
                                 error_messages={'required': _("Votre accord est nécessaire pour créer le compte.")})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['status'].choices = [('', _('Sélectionnez votre profil'))] + list(ParticipantProfile.Status.choices)
        attrs = {'prenom': 'given-name', 'nom': 'family-name', 'email': 'email', 'organization': 'organization'}
        for name, field in self.fields.items():
            css = 'form-check-input' if name == 'consent' else 'form-select' if name == 'status' else 'form-control'
            field.widget.attrs.setdefault('class', css)
            if name in attrs:
                field.widget.attrs['autocomplete'] = attrs[name]

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            raise forms.ValidationError(_("Un compte existe déjà avec cette adresse. Connectez-vous ou utilisez « Mot de passe oublié »."))
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get('password1'), cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', _("Les deux mots de passe ne correspondent pas."))
        elif p1:
            user = User(username=cleaned.get('email', ''), email=cleaned.get('email', ''),
                        prenom=cleaned.get('prenom', ''), nom=cleaned.get('nom', ''))
            try:
                password_validation.validate_password(p1, user)
            except forms.ValidationError as error:
                self.add_error('password1', error)
        return cleaned

    def save(self, language='fr'):
        data = self.cleaned_data
        user = User(username=data['email'], email=data['email'], prenom=data['prenom'], nom=data['nom'],
                    first_name=data['prenom'], last_name=data['nom'], role=PARTICIPANT_ROLE, is_active=False)
        user.set_password(data['password1'])
        user.save()
        ParticipantProfile.objects.create(user=user, status=data['status'], organization=data['organization'],
                                          language=language)
        return user


class SiteLoginForm(forms.Form):
    """Connexion unique pour tout le monde (équipe et participants) : e-mail ou identifiant, puis mot de passe.
    L'aiguillage (backoffice ou espace participant) se fait après la connexion, côté serveur."""
    identifier = forms.CharField(label=_("Adresse e-mail ou identifiant"), max_length=254,
                                 widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'username',
                                                               'autocapitalize': 'none', 'autofocus': True}))
    password = forms.CharField(label=_("Mot de passe"), strip=False,
                               widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'current-password'}))

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        from django.db.models import Q
        cleaned = super().clean()
        identifier, password = (cleaned.get('identifier') or '').strip(), cleaned.get('password')
        if identifier and password:
            account = User.objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier)).first()
            if account is not None:
                self.user = authenticate(self.request, username=account.username, password=password)
            if self.user is None:
                if account is not None and account.check_password(password):
                    if not account.is_active and account.role == PARTICIPANT_ROLE:
                        raise forms.ValidationError(
                            _("Votre adresse n'est pas encore confirmée : ouvrez le lien reçu par e-mail."), code='inactive')
                    raise forms.ValidationError(
                        _("Ce compte ne permet pas de se connecter. Contactez l'équipe Zabantu si besoin."), code='no_access')
                raise forms.ValidationError(_("Identifiant ou mot de passe incorrect."), code='invalid')
        return cleaned
