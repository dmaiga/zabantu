"""Événements et leur fichier de calendrier."""
from datetime import timedelta, timezone as dt_timezone
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import strip_tags
from django.utils.translation import gettext as _

from events.models import Event, EventIntervenant
from zabantu.i18n import page_translation_context

from .. import seo


def _event_when(event):
    """Date de l'événement lisible : « 12 mai 2026 · 09:00 – 17:00 »."""
    start = timezone.localtime(event.date)
    day = date_format(start, "j F Y")
    if not event.end_date:
        return f"{day} · {date_format(start, 'H:i')}"
    end = timezone.localtime(event.end_date)
    if end.date() == start.date():
        return f"{day} · {date_format(start, 'H:i')} – {date_format(end, 'H:i')}"
    return f"{day} {date_format(start, 'H:i')} → {date_format(end, 'j F Y H:i')}"


def public_event_list(request):
    """Liste des événements publics : à venir, puis passés (paginés)"""
    now = timezone.now()
    published = Event.objects.filter(status='published')
    type_choices = dict(Event.EVENT_TYPE_CHOICES)

    current_type = request.GET.get('type')
    if current_type not in type_choices:
        current_type = ''

    # Les séminaires Gɛlɛkan (programme phare) sont présentés à part
    gelekan_events = published.filter(event_type='seminaire')
    others = published.exclude(event_type='seminaire')

    upcoming_events = others.filter(date__gte=now).order_by('date')
    past_qs = others.filter(date__lt=now).order_by('-date')
    if current_type == 'seminaire':
        upcoming_events = upcoming_events.none()
        past_qs = past_qs.none()
    elif current_type:
        upcoming_events = upcoming_events.filter(event_type=current_type)
        past_qs = past_qs.filter(event_type=current_type)

    show_gelekan = current_type in ('', 'seminaire')
    gelekan_upcoming = gelekan_events.filter(date__gte=now).order_by('date') if show_gelekan else []
    gelekan_past = gelekan_events.filter(date__lt=now).order_by('-date') if show_gelekan else []
    if show_gelekan and not current_type:
        gelekan_past = gelekan_past[:6]  # les 6 dernières éditions ; le filtre « Séminaires Gɛlɛkan » les montre toutes

    past_events = Paginator(past_qs, 9).get_page(request.GET.get('page'))

    counts = {item['event_type']: item['n'] for item in others.values('event_type').annotate(n=Count('id'))}
    type_filters = [(key, label, counts.get(key, 0)) for key, label in Event.EVENT_TYPE_CHOICES
                    if key != 'seminaire' and counts.get(key)]

    return render(request, 'site_web/public_event_list.html', {
        'upcoming_events': upcoming_events,
        'past_events': past_events,
        'gelekan_upcoming': gelekan_upcoming,
        'gelekan_past': gelekan_past,
        'gelekan_total': gelekan_events.count(),
        'current_type': current_type,
        'type_filters': type_filters,
        'total_events': others.count(),
    })


def public_event_detail(request, pk):
    """Détail d'un événement public"""
    event = get_object_or_404(
        Event, 
        pk=pk,
        status='published'  
    )
    
    # Récupérer les intervenants avec leurs rôles
    event_intervenants = EventIntervenant.objects.filter(event=event).select_related('intervenant')
    
    # Grouper les intervenants par rôle
    intervenants_par_role = {}
    for event_intervenant in event_intervenants:
        role = event_intervenant.get_role_display()
        if role not in intervenants_par_role:
            intervenants_par_role[role] = []
        intervenants_par_role[role].append(event_intervenant.intervenant)
    
    now = timezone.now()
    is_past_event = event.date < now

    # Événements similaires (même type) : les plus récents d'abord
    similar_events = Event.objects.filter(
        status='published',  
        event_type=event.event_type
    ).exclude(pk=event.pk).order_by('-date')[:3]

    # Lien « Ajouter à Google Agenda »
    start_utc = event.date.astimezone(dt_timezone.utc)
    end_utc = (event.end_date or event.date + timedelta(hours=2)).astimezone(dt_timezone.utc)
    google_calendar_url = "https://calendar.google.com/calendar/render?" + urlencode({
        'action': 'TEMPLATE',
        'text': event.t.title,
        'dates': f"{start_utc:%Y%m%dT%H%M%SZ}/{end_utc:%Y%m%dT%H%M%SZ}",
        'details': strip_tags(event.t.content or '')[:400] + "\n" + request.build_absolute_uri(),
        'location': event.location or '',
    })

    return render(request, 'site_web/public_event_detail.html', {
        'event': event,
        'seo': seo.event_seo(request, event),
        'now': now,
        'time_range': _event_when(event),
        'is_past_event': is_past_event,
        'google_calendar_url': google_calendar_url,
        'intervenants_par_role': intervenants_par_role,
        'event_intervenants': event_intervenants,
        'similar_events': similar_events,
        **page_translation_context(event),
    })


def _ics_escape(text):
    return (text.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,')
                .replace('\r\n', '\\n').replace('\n', '\\n'))


def public_event_ics(request, pk):
    """Fichier .ics pour ajouter l'événement à n'importe quel agenda"""
    event = get_object_or_404(Event, pk=pk, status='published')
    start = event.date.astimezone(dt_timezone.utc)
    end = (event.end_date or event.date + timedelta(hours=2)).astimezone(dt_timezone.utc)
    description = strip_tags(event.t.content or '')[:500]
    lines = [
        'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Zabantu//Evenements//FR', 'CALSCALE:GREGORIAN',
        'BEGIN:VEVENT',
        f'UID:event-{event.pk}@zabantu',
        f'DTSTAMP:{timezone.now().astimezone(dt_timezone.utc):%Y%m%dT%H%M%SZ}',
        f'DTSTART:{start:%Y%m%dT%H%M%SZ}',
        f'DTEND:{end:%Y%m%dT%H%M%SZ}',
        f'SUMMARY:{_ics_escape(event.t.title)}',
        f'DESCRIPTION:{_ics_escape(description)}',
        f'LOCATION:{_ics_escape(event.location or "")}',
        f'URL:{request.build_absolute_uri(reverse("public_event_detail", args=[event.pk]))}',
        'END:VEVENT', 'END:VCALENDAR',
    ]
    response = HttpResponse('\r\n'.join(lines) + '\r\n', content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{_("evenement")}-{event.pk}.ics"'
    return response
