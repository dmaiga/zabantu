from django import forms
from django.db.models import Q

from .models import CustomUser


class MemberFilterForm(forms.Form):
    """Filtres de la liste des membres ; une valeur invalide est ignorée."""
    q = forms.CharField(required=False)
    origin = forms.ChoiceField(required=False, choices=[
        ('', 'Tous les membres'), ('team', "Ajoutés par l'équipe"), ('site', 'Arrivés par le site')])

    def apply(self, queryset):
        self.is_valid()  # cleaned_data ne garde que les champs valides
        data = self.cleaned_data
        if data.get('q'):
            q = data['q']
            queryset = queryset.filter(
                Q(nom__icontains=q) | Q(prenom__icontains=q) | Q(email__icontains=q) | Q(department__icontains=q)
                | Q(phone_number__icontains=q))
        if data.get('origin'):
            queryset = queryset.filter(from_site=data['origin'] == 'site')   # voir membership.current_members
        return queryset
