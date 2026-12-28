"""Plusieurs compteurs en une seule requête SQL : le menu, le tableau de bord et les onglets en affichent beaucoup."""
from django.db.models import Count, IntegerField, Subquery, Value
from django.db.models.functions import Coalesce

from .models import CustomUser


def count_all(user, **querysets):
    """{nom: nombre de lignes de chaque requête}, lu en un aller-retour vers la base.

    Chaque compte est une sous-requête de la ligne de `user` (une ligne qui existe toujours)."""
    columns = {
        f'n_{name}': Coalesce(Subquery(
            queryset.order_by().annotate(_one=Value(1)).values('_one').annotate(_n=Count('pk', distinct=True)).values('_n'),
            output_field=IntegerField()), 0)
        for name, queryset in querysets.items()}
    row = CustomUser.objects.filter(pk=user.pk).order_by().values(**columns).first() or {}
    return {name: row.get(f'n_{name}', 0) for name in querysets}


def pending_querysets():
    """Ce qui attend un modérateur : pastilles du menu et liste « À traiter » du tableau de bord."""
    from courses.models import Enrollment
    from site_web.models import ContactMessage, MembershipApplication
    return {
        'pending_applications': MembershipApplication.objects.filter(status=MembershipApplication.Status.PENDING),
        'unread_messages': ContactMessage.objects.filter(is_read=False),
        'pending_enrollments': Enrollment.objects.filter(status=Enrollment.Status.PENDING),
    }


def menu_counts(request):
    """Compteurs du menu, calculés au plus une fois par page (`request.menu_counts` si la vue les a déjà)."""
    counts = getattr(request, 'menu_counts', None)
    if counts is None:
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and getattr(user, 'role', '') in ('admin', 'moderateur'):
            counts = count_all(user, **pending_querysets())
        else:
            counts = dict.fromkeys(('pending_applications', 'unread_messages', 'pending_enrollments'), 0)
        request.menu_counts = counts
    return counts
