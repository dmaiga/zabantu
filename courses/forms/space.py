"""Espace participant : candidature, profils et adhésion."""
from django import forms
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from zabantu.validators import validate_image

from ..models import Enrollment, ParticipantProfile

User = get_user_model()


MAX_WORDS = 150


def _count_words(value):
    return len((value or '').split())


class EnrollmentForm(forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = ['motivation', 'expectations']
        widgets = {
            'motivation': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'data-max-words': MAX_WORDS}),
            'expectations': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'data-max-words': MAX_WORDS}),
        }

    def _limit(self, name):
        value = (self.cleaned_data.get(name) or '').strip()
        if _count_words(value) > MAX_WORDS:
            raise forms.ValidationError(_("Maximum %(n)s mots.") % {'n': MAX_WORDS})
        return value

    def clean_motivation(self):
        return self._limit('motivation')

    def clean_expectations(self):
        return self._limit('expectations')


class ParticipantProfileForm(forms.ModelForm):
    """Profil modifiable dans l'espace participant : identité (compte) et profil (formations)."""
    prenom = forms.CharField(label=_("Prénom"), max_length=100, widget=forms.TextInput(attrs={'class': 'form-control'}))
    nom = forms.CharField(label=_("Nom"), max_length=100, widget=forms.TextInput(attrs={'class': 'form-control'}))

    class Meta:
        model = ParticipantProfile
        fields = ['status', 'organization', 'notify_cohorts']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'organization': forms.TextInput(attrs={'class': 'form-control'}),
            'notify_cohorts': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance.user
        self.fields['prenom'].initial, self.fields['nom'].initial = user.prenom, user.nom
        self.order_fields(['prenom', 'nom', 'status', 'organization', 'notify_cohorts'])

    def save(self, commit=True):
        profile = super().save(commit)
        user = profile.user
        user.prenom = user.first_name = self.cleaned_data['prenom']
        user.nom = user.last_name = self.cleaned_data['nom']
        user.save(update_fields=['prenom', 'nom', 'first_name', 'last_name'])
        return profile


class MemberPublicProfileForm(forms.ModelForm):
    """Profil public d'un membre, modifiable une fois l'adhésion validée (même contenu que la demande
    d'adhésion : voir MembershipLightForm.PUBLIC_FIELDS), affiché sur la page des membres du site."""

    class Meta:
        model = User
        fields = ['profile_picture', 'bio', 'social_linkedin', 'social_facebook', 'social_twitter',
                  'social_instagram', 'scholar_link', 'personal_website']
        widgets = {
            'profile_picture': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'bio': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'social_linkedin': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.linkedin.com/in/…'}),
            'social_facebook': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.facebook.com/…'}),
            'social_twitter': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://x.com/…'}),
            'social_instagram': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.instagram.com/…'}),
            'scholar_link': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://scholar.google.com/…'}),
            'personal_website': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://…'}),
        }
        labels = {
            'profile_picture': _("Photo de profil"),
            'bio': _("Courte biographie"),
            'social_linkedin': _("LinkedIn"),
            'social_facebook': _("Facebook"),
            'social_twitter': _("Twitter / X"),
            'social_instagram': _("Instagram"),
            'scholar_link': _("Google Scholar"),
            'personal_website': _("Site web personnel"),
        }

    def clean_profile_picture(self):
        from site_web.forms import MAX_PHOTO_MB
        photo = self.cleaned_data.get('profile_picture')
        if photo and getattr(photo, 'size', None) and photo.size > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(_("La photo ne doit pas dépasser %(n)s Mo.") % {'n': MAX_PHOTO_MB})
        return photo


class MembershipLightForm(forms.Form):
    """Demande d'adhésion depuis l'espace participant : nom, e-mail et profil sont déjà connus."""
    city = forms.CharField(label=_("Ville de résidence"), max_length=120, required=False,
                           widget=forms.TextInput(attrs={'class': 'form-control'}))
    country = forms.CharField(label=_("Pays de résidence"), max_length=120, required=False,
                              widget=forms.TextInput(attrs={'class': 'form-control'}))
    city_country = forms.CharField(label=_("Ville et pays de résidence"), max_length=255, required=False,
                                   widget=forms.HiddenInput())
    institution = forms.CharField(label=_("Institution d'affiliation"), max_length=255,
                                  widget=forms.TextInput(attrs={'class': 'form-control'}))
    phone = forms.CharField(label=_("Téléphone (WhatsApp, si disponible)"), max_length=30, required=False,
                            widget=forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'tel'}))
    research_interests = forms.CharField(label=_("Principaux centres de recherche"),
                                         widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}))
    contribution = forms.CharField(label=_("Comment souhaitez-vous contribuer aux activités de Zabantu ? (max 100 mots)"),
                                   widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 4}))
    # Profil public (facultatif) : repris sur la page « Membres » si l'adhésion est validée
    profile_picture = forms.ImageField(label=_("Photo de profil"), required=False, validators=[validate_image],
                                       widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}))
    bio = forms.CharField(label=_("Courte biographie"), required=False,
                          widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 4}))
    social_linkedin = forms.URLField(label=_("LinkedIn"), required=False,
                                     widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.linkedin.com/in/…'}))
    scholar_link = forms.URLField(label=_("Google Scholar"), required=False,
                                  widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://scholar.google.com/…'}))
    personal_website = forms.URLField(label=_("Site web personnel"), required=False,
                                      widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://…'}))

    def clean(self):
        cleaned = super().clean()
        city, country = cleaned.get('city', '').strip(), cleaned.get('country', '').strip()
        legacy = cleaned.get('city_country', '').strip()
        if not city and not country and legacy:
            parts = [part.strip() for part in legacy.split(',', 1)]
            city, country = parts[0], parts[1] if len(parts) > 1 else ''
        legacy_only = bool(legacy and not cleaned.get('city') and not cleaned.get('country'))
        if not city:
            self.add_error('city', _("Indiquez votre ville de résidence."))
        if not country and not legacy_only:
            self.add_error('country', _("Indiquez votre pays de résidence."))
        cleaned['city'], cleaned['country'] = city, country
        cleaned['city_country'] = f'{city}, {country}' if city and country else city or country
        return cleaned
    social_facebook = forms.URLField(label=_("Facebook"), required=False,
                                     widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.facebook.com/…'}))
    social_twitter = forms.URLField(label=_("Twitter / X"), required=False,
                                    widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://x.com/…'}))
    social_instagram = forms.URLField(label=_("Instagram"), required=False,
                                      widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.instagram.com/…'}))
    PUBLIC_FIELDS = ('bio', 'social_linkedin', 'scholar_link', 'personal_website', 'social_facebook',
                     'social_twitter', 'social_instagram')

    consent = forms.BooleanField(label=_("J'autorise l'utilisation des informations fournies pour le traitement de ma demande d'adhésion et la prise de contact avec moi."),
                                 widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
                                 error_messages={'required': _("Votre consentement est nécessaire pour traiter la demande.")})

    def clean_profile_picture(self):
        from site_web.forms import MAX_PHOTO_MB
        photo = self.cleaned_data.get('profile_picture')
        if photo and photo.size > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(_("La photo ne doit pas dépasser %(n)s Mo.") % {'n': MAX_PHOTO_MB})
        return photo

    def clean_contribution(self):
        value = self.cleaned_data['contribution'].strip()
        if _count_words(value) > 100:
            raise forms.ValidationError(_("Maximum %(n)s mots.") % {'n': 100})
        return value

    def save(self, user, language):
        from site_web.models import MembershipApplication
        profile = user.participant_profile
        data = self.cleaned_data
        return MembershipApplication.objects.create(
            full_name=user.get_full_name(), email=user.email, phone=data['phone'], city=data['city'], country=data['country'], city_country=data['city_country'],
            academic_status=profile.status, institution=data['institution'],
            research_interests=data['research_interests'], contribution=data['contribution'], career_benefit='',
            how_heard_choices=['autre'], how_heard="Compte participant (formations)", consent=True, language=language,
            profile_picture=data.get('profile_picture') or None,
            **{name: data.get(name) or '' for name in self.PUBLIC_FIELDS})
