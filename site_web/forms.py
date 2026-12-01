from django import forms
from django.utils.translation import gettext_lazy as _
from .models import NewsletterSubscriber

class NewsletterForm(forms.ModelForm):
    class Meta:
        model = NewsletterSubscriber
        fields = ['email']
        widgets = {
            'email': forms.EmailInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': _('Votre email'),
                'required': True,
            })
        }

# users/forms.py ou site_web/forms.py

from django import forms
from .models import ContactMessage, MembershipApplication
from django import forms
from .models import ContactMessage
from .antispam import AntiSpamMixin

class ContactForm(AntiSpamMixin, forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ['name', 'last_name', 'phone', 'email', 'subject', 'message']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': _('Votre nom')}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': _('Votre prénom')}),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '+223 XX XX XX XX',
                'pattern': r'^\+?[\d\s]{10,}$'
            }),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': _('Votre email')}),
            # Valeurs enregistrées en français (lues dans le backoffice) ; seuls les libellés sont traduits
            'subject': forms.Select(attrs={'class': 'form-select'}, choices=[
                ('', _('Sélectionnez un sujet')),
                ('collaboration', _('Collaboration')),
                ('information', _('Demande d\'information')),
                ('Confirmation de don', _('Confirmation de don')),
                ('other', _('Autre'))
            ]),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': _('Votre message')}),
        }
    
    # Ajouter des labels si nécessaire
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['name'].label = _("Nom")
        self.fields['last_name'].label = _("Prénom")
        self.fields['phone'].label = _("Téléphone")
        self.fields['email'].label = _("Email")
        self.fields['subject'].label = _("Sujet")
        self.fields['message'].label = _("Message")



MAX_WORDS = 100
MAX_PHOTO_MB = 5


class MembershipApplicationForm(AntiSpamMixin, forms.ModelForm):
    city = forms.CharField(label=_("Ville de résidence"), max_length=120, required=False,
                           widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'address-level2'}))
    country = forms.CharField(label=_("Pays de résidence"), max_length=120, required=False,
                              widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'country-name'}))
    city_country = forms.CharField(required=False, widget=forms.HiddenInput())
    how_heard_choices = forms.MultipleChoiceField(
        label=_("Comment avez-vous entendu parler de Zabantu ?"),
        choices=MembershipApplication.HowHeard.choices,
        widget=forms.CheckboxSelectMultiple,
        error_messages={'required': _("Sélectionnez au moins une réponse.")},
    )

    class Meta:
        model = MembershipApplication
        fields = [
            'full_name', 'email', 'phone', 'city', 'country', 'city_country',
            'academic_status', 'institution',
            'research_interests',
            'how_heard_choices', 'how_heard', 'contribution', 'career_benefit',
            'profile_picture', 'bio',
            'social_linkedin', 'social_facebook', 'social_twitter', 'social_instagram',
            'scholar_link', 'personal_website',
            'consent',
        ]
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email', 'inputmode': 'email'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+223 XX XX XX XX',
                                            'autocomplete': 'tel', 'inputmode': 'tel'}),
            'city_country': forms.HiddenInput(),
            'academic_status': forms.Select(attrs={'class': 'form-select'}),
            'institution': forms.TextInput(attrs={'class': 'form-control'}),
            'research_interests': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'how_heard': forms.TextInput(attrs={'class': 'form-control', 'placeholder': _('Si « Autre », précisez')}),
            'contribution': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'data-max-words': MAX_WORDS}),
            'career_benefit': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'data-max-words': MAX_WORDS}),
            'profile_picture': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'bio': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'social_linkedin': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.linkedin.com/in/…'}),
            'social_facebook': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.facebook.com/…'}),
            'social_twitter': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://x.com/…'}),
            'social_instagram': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://www.instagram.com/…'}),
            'scholar_link': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://scholar.google.com/…'}),
            'personal_website': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://…'}),
            'consent': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'contribution': _("Comment souhaitez-vous contribuer aux activités de Zabantu ? (max 100 mots)"),
            'career_benefit': _("Comment adhérer à Zabantu peut-il vous aider à avancer dans votre carrière de chercheur(se) ? (max 100 mots)"),
            'bio': _("Courte biographie"),
            'consent': _("J'autorise l'utilisation des informations fournies pour le traitement de ma demande "
                         "d'adhésion et la prise de contact avec moi."),
        }

    # Étape de l'assistant (wizard) à laquelle appartient chaque champ
    STEP_FIELDS = [
        ['full_name', 'email', 'phone', 'city', 'country'],
        ['academic_status', 'institution', 'research_interests'],
        ['how_heard_choices', 'how_heard', 'contribution', 'career_benefit'],
        ['profile_picture', 'bio', 'social_linkedin', 'social_facebook', 'social_twitter',
         'social_instagram', 'scholar_link', 'personal_website'],
        ['consent'],
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.city_country and not (self.instance.city or self.instance.country):
            parts = [part.strip() for part in self.instance.city_country.split(',', 1)]
            self.initial.setdefault('city', parts[0])
            self.initial.setdefault('country', parts[1] if len(parts) > 1 else '')
        self.fields['academic_status'].choices = [('', _('Sélectionnez votre statut'))] + list(
            MembershipApplication.AcademicStatus.choices)
        self.fields['consent'].required = True
        self.fields['consent'].error_messages['required'] = _("Votre consentement est nécessaire pour traiter la demande.")

    def clean(self):
        cleaned = super().clean()
        city = cleaned.get('city', '').strip()
        country = cleaned.get('country', '').strip()
        legacy = cleaned.get('city_country', '').strip()
        if not city and not country and legacy:
            parts = [part.strip() for part in legacy.split(',', 1)]
            city, country = parts[0], parts[1] if len(parts) > 1 else ''
        if not city:
            self.add_error('city', _("Indiquez votre ville de résidence."))
        if not country:
            self.add_error('country', _("Indiquez votre pays de résidence."))
        cleaned['city'], cleaned['country'] = city, country
        cleaned['city_country'] = f'{city}, {country}' if city and country else city or country
        return cleaned
        self.fields['how_heard'].required = False

    def first_error_step(self):
        """Index (0-based) de la première étape contenant une erreur, pour rouvrir le wizard dessus."""
        for index, names in enumerate(self.STEP_FIELDS):
            if any(name in self.errors for name in names):
                return index
        return 0

    def _clean_words(self, name):
        value = (self.cleaned_data.get(name) or '').strip()
        if len(value.split()) > MAX_WORDS:
            raise forms.ValidationError(_("Maximum %(n)s mots.") % {'n': MAX_WORDS})
        return value

    def clean_contribution(self):
        return self._clean_words('contribution')

    def clean_career_benefit(self):
        return self._clean_words('career_benefit')

    def clean_profile_picture(self):
        photo = self.cleaned_data.get('profile_picture')
        if photo and photo.size > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(_("La photo ne doit pas dépasser %(n)s Mo.") % {'n': MAX_PHOTO_MB})
        return photo

    def clean(self):
        cleaned = super().clean()
        if 'autre' in (cleaned.get('how_heard_choices') or []) and not (cleaned.get('how_heard') or '').strip():
            self.add_error('how_heard', _("Précisez votre réponse."))
        return cleaned


class NewsletterSubscribeForm(AntiSpamMixin, forms.Form):
    email = forms.EmailField(max_length=254)
