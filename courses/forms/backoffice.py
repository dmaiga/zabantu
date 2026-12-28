"""Backoffice : cours, fichiers, cohortes et annonces."""
from django import forms
from django_summernote.widgets import SummernoteWidget

from users.formsupport import SectionedFormMixin

from ..models import Cohort, Course, CourseFile


class CourseForm(SectionedFormMixin, forms.ModelForm):
    sections = (('Cours', ('title', 'summary')),)

    class Meta:
        model = Course
        fields = ['title', 'summary', 'title_en', 'summary_en']
        widgets = {'summary': forms.Textarea(attrs={'rows': 6})}
        help_texts = {'summary': "Présentation affichée aux participants : objectifs, contenu, public visé."}


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'class': 'form-control'}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(item, initial) for item in data]
        return [single(data, initial)] if data else []


class CourseFilesForm(forms.Form):
    """Ajout de plusieurs fichiers d'un coup ; chacun est contrôlé (format, poids)."""
    files = MultipleFileField(label="Fichiers", help_text="PDF, Word, PowerPoint, Excel, OpenDocument, ZIP, texte ; 50 Mo au plus par fichier.")

    def clean_files(self):
        from ..models import validate_course_file
        files = self.cleaned_data['files']
        for upload in files:
            try:
                validate_course_file(upload)
            except forms.ValidationError as error:
                raise forms.ValidationError(f"{upload.name} : {error.messages[0]}")
        return files


class CourseFileTitleForm(forms.ModelForm):
    class Meta:
        model = CourseFile
        fields = ['title', 'order']


class CohortForm(SectionedFormMixin, forms.ModelForm):
    sections = (
        ('Cohorte', ('name', 'description')),
        ('Inscriptions', ('opens_on', 'closes_on')),
        ('Accès aux cours', ('access_starts_on', 'access_type', 'access_ends_on')),
        ('Cours', ('courses',)),
    )

    class Meta:
        model = Cohort
        fields = ['name', 'description', 'opens_on', 'closes_on', 'access_starts_on', 'access_type', 'access_ends_on', 'courses',
                  'name_en', 'description_en']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 5}),
            'opens_on': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'closes_on': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'access_starts_on': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'access_type': forms.RadioSelect,
            'access_ends_on': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'courses': forms.CheckboxSelectMultiple,
        }
        help_texts = {
            'opens_on': "Dès ce jour, la cohorte apparaît sur la page « Formations » et les participants sont prévenus par e-mail.",
            'closes_on': "Dernier jour pour s'inscrire. La sélection des participants reste possible après cette date.",
            'access_starts_on': "Date de début de la formation : les participants acceptés auront accès aux cours à partir de ce jour.",
            'access_type': "Après le début d'accès, les cours restent accessibles sans limite ou jusqu'à la date choisie ci-dessous.",
            'access_ends_on': "Après cette date, l'accès aux cours de la cohorte est coupé automatiquement.",
            'courses': "Cours que les participants acceptés pourront consulter.",
        }

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('access_type') == Cohort.AccessType.UNLIMITED:
            cleaned_data['access_ends_on'] = None
        return cleaned_data


class CohortAnnounceForm(SectionedFormMixin, forms.Form):
    """Campagne e-mail annonçant une cohorte : abonnés de l'info-lettre et anciens participants."""
    sections = (('Message', ('subject', 'message')), ('Destinataires', ('to_subscribers', 'to_participants')))
    subject = forms.CharField(label="Objet de l'e-mail", max_length=200)
    message = forms.CharField(label="Message", widget=SummernoteWidget())
    to_subscribers = forms.BooleanField(label="Abonnés de l'info-lettre", required=False, initial=True)
    to_participants = forms.BooleanField(label="Anciens participants (déjà inscrits à une autre formation)",
                                         required=False, initial=True)

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get('to_subscribers') and not cleaned.get('to_participants'):
            raise forms.ValidationError("Choisissez au moins un public.")
        return cleaned
