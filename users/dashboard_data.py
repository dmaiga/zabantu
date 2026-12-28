"""Données du tableau de bord, en trois temps : ce qui est à faire, ce qui se passe, ce qui s'est passé.

Un administrateur ou modérateur voit tout le site ; un membre autorisé ne voit que ses propres contenus."""
from datetime import timedelta

from django.contrib.contenttypes.prefetch import GenericPrefetch
from django.db.models import Exists, OuterRef
from django.urls import reverse
from django.utils import timezone

from articles.models import Article, Guelekan
from events.models import Event, EventIntervenant
from site_web.models import (ContactMessage, MembershipApplication, NewsletterCampaign, NewsletterSubscriber,
                             PublicationNotice)

from .counters import count_all, pending_querysets
from .models import CustomUser

SOON = timedelta(days=14)


def _item(count, label, hint, url, icon, tone, cta):
    return {'count': count, 'label': label, 'hint': hint, 'url': url, 'icon': icon, 'tone': tone, 'cta': cta}


def _plural(count, singular, plural):
    return singular if count == 1 else plural


def counts(user):
    """Tous les nombres du tableau de bord et du menu, en une seule requête."""
    now = timezone.now()
    month_ago = now - timedelta(days=30)
    if not user.can_moderate:
        mine = Article.objects.filter(authors=user)
        return count_all(
            user,
            drafts=mine.filter(status='draft'),
            published=mine.filter(status='published'),
            my_event_drafts=Event.objects.filter(author=user, status='draft', date__gte=now),
            upcoming_events=Event.objects.filter(status='published', date__gte=now),
        )
    published = Article.objects.filter(status='published')
    seminars = Guelekan.objects.filter(status='published')
    members = CustomUser.objects.filter(is_active=True, role__in=CustomUser.LISTED_ROLES)
    subscribers = NewsletterSubscriber.objects.filter(is_active=True)
    guests = EventIntervenant.objects.filter(event=OuterRef('pk'))
    return count_all(
        user,
        **pending_querysets(),
        soon_drafts=Event.objects.filter(status='draft', date__gte=now, date__lte=now + SOON),
        seminars_without_guests=Event.objects.filter(~Exists(guests), event_type='seminaire', date__gte=now),
        drafts=Article.objects.filter(status='draft'),
        seminar_drafts=Guelekan.objects.filter(status='draft'),
        campaign_drafts=NewsletterCampaign.objects.filter(status='draft'),
        published=published,
        published_recent=published.filter(publish_at__gte=month_ago),
        seminars=seminars,
        seminars_recent=seminars.filter(publish_at__gte=month_ago),
        upcoming_events=Event.objects.filter(status='published', date__gte=now),
        members=members,
        members_recent=members.filter(date_joined__gte=month_ago),
        subscribers=subscribers,
        subscribers_recent=subscribers.filter(subscribed_at__gte=month_ago),
    )


def todo_items(user, n=None):
    """Ce qui attend une action, du plus urgent au moins urgent. Les éléments à zéro n'apparaissent pas."""
    n = n or counts(user)
    items = []

    if user.can_moderate:
        soon_drafts = n['soon_drafts']
        items.append(_item(
            soon_drafts, _plural(soon_drafts, 'événement proche encore en brouillon', 'événements proches encore en brouillon'),
            'Ils ont lieu dans les 14 jours : publiez-les pour que le public les voie.',
            reverse('event_list') + '?status=draft&when=upcoming', 'fa-calendar-xmark', 'danger', 'Voir'))

        seminars_without_guests = n['seminars_without_guests']
        items.append(_item(
            seminars_without_guests,
            _plural(seminars_without_guests, 'séminaire Gɛlɛkan à venir sans invité', 'séminaires Gɛlɛkan à venir sans invité'),
            "Ajoutez les professeurs et invités attendus.",
            reverse('event_list') + '?type=seminaire&when=upcoming', 'fa-microphone-lines', 'warning', 'Compléter'))

        pending = n['pending_applications']
        items.append(_item(
            pending, _plural(pending, "demande d'adhésion à examiner", "demandes d'adhésion à examiner"),
            "Les candidats attendent une réponse.",
            reverse('membership_application_list') + '?status=pending', 'fa-user-check', 'warning', 'Examiner'))

        unread = n['unread_messages']
        items.append(_item(
            unread, _plural(unread, 'message non lu', 'messages non lus'),
            'Reçus depuis le formulaire de contact.',
            reverse('contact_message_list') + '?status=unread', 'fa-comments', 'warning', 'Lire'))

        drafts = n['drafts']
        items.append(_item(
            drafts, _plural(drafts, 'publication en brouillon', 'publications en brouillon'),
            'À relire, publier ou programmer.',
            reverse('article_list') + '?status=draft', 'fa-file-pen', 'secondary', 'Ouvrir'))

        seminar_drafts = n['seminar_drafts']
        items.append(_item(
            seminar_drafts, _plural(seminar_drafts, 'Gɛlɛkan en brouillon', 'Gɛlɛkan en brouillon'),
            "Comptes rendus de séminaires à finaliser.",
            reverse('guelekan_list') + '?status=draft', 'fa-microphone-lines', 'secondary', 'Ouvrir'))

        campaigns = n['campaign_drafts']
        items.append(_item(
            campaigns, _plural(campaigns, "campagne d'info-lettre en brouillon", "campagnes d'info-lettre en brouillon"),
            "Pas encore envoyées aux abonnés.",
            reverse('newsletter_campaign_list'), 'fa-envelope', 'secondary', 'Ouvrir'))
    else:
        mine = n['drafts']
        items.append(_item(
            mine, _plural(mine, 'de vos publications en brouillon', 'de vos publications en brouillon'),
            'Terminez-les : un modérateur pourra ensuite les publier.',
            reverse('article_list') + '?status=draft', 'fa-file-pen', 'secondary', 'Ouvrir'))
        my_events = n['my_event_drafts']
        items.append(_item(
            my_events, _plural(my_events, 'de vos événements à venir en brouillon', 'de vos événements à venir en brouillon'),
            'Ils ne sont pas encore visibles du public.',
            reverse('event_list') + '?status=draft&when=upcoming', 'fa-calendar-days', 'secondary', 'Ouvrir'))

    return [item for item in items if item['count']]


def current_state(user, n=None):
    """Les chiffres du moment, avec ce qui s'est ajouté depuis 30 jours."""
    n = n or counts(user)
    if user.can_moderate:
        stats = [
            ('Publications publiées', n['published'], n['published_recent'], 'fa-file-lines'),
            ('Séminaires Gɛlɛkan', n['seminars'], n['seminars_recent'], 'fa-microphone-lines'),
            ('Événements à venir', n['upcoming_events'], None, 'fa-calendar-days'),
            ('Membres', n['members'], n['members_recent'], 'fa-users'),
            ("Abonnés à l'info-lettre", n['subscribers'], n['subscribers_recent'], 'fa-envelope'),
        ]
    else:
        stats = [
            ('Vos publications publiées', n['published'], None, 'fa-file-lines'),
            ('Vos brouillons', n['drafts'], None, 'fa-file-pen'),
            ('Événements à venir', n['upcoming_events'], None, 'fa-calendar-days'),
        ]
    return [{'label': label, 'value': value, 'recent': recent, 'icon': icon} for label, value, recent, icon in stats]


def upcoming_events(user, limit=5):
    now = timezone.now()
    events = Event.objects.filter(date__gte=now).defer('content', 'content_en').order_by('date')
    if not user.can_moderate:
        events = events.filter(status='published') | events.filter(author=user)
        events = events.order_by('date')
    return list(events.distinct()[:limit])


def scheduled_items(user):
    """Publications programmées, de la plus proche à la plus lointaine."""
    articles = Article.objects.filter(status='scheduled').only('title', 'slug', 'publish_at')
    seminars = Guelekan.objects.filter(status='scheduled').only('title', 'slug', 'publish_at')
    if not user.can_moderate:
        articles, seminars = articles.filter(authors=user), seminars.none()
    entries = [{'title': a.title, 'when': a.publish_at, 'url': reverse('article_detail', args=[a.slug])} for a in articles]
    entries += [{'title': g.title, 'when': g.publish_at, 'url': reverse('guelekan_detail', args=[g.slug])} for g in seminars]
    return sorted(entries, key=lambda e: e['when'])[:5]


def latest_received(user, limit=5):
    """Les dernières entrées reçues du public : messages, demandes d'adhésion, abonnés (modérateurs seulement)."""
    if not user.can_moderate:
        return None
    return {
        'messages': list(ContactMessage.objects.order_by('-created_at')[:limit]),
        'applications': list(MembershipApplication.objects.order_by('-created_at')[:limit]),
        'subscribers': list(NewsletterSubscriber.objects.order_by('-subscribed_at')[:limit]),
    }


def announced_content(lookup='content_object'):
    """Contenus annoncés (publication, Gɛlɛkan ou événement), lus en une requête par type et sans leur texte."""
    return GenericPrefetch(lookup, [
        Article.objects.only('title'), Guelekan.objects.only('title'),
        Event.objects.only('title', 'status')])   # le nom d'un événement contient son statut


def recent_activity(user, limit=12, received=None):
    """Ce qui s'est passé récemment, du plus récent au plus ancien. `received` : résultat de latest_received, s'il est connu."""
    events = []

    def add(when, icon, text, url=None, tone='secondary'):
        if when:
            events.append({'when': when, 'icon': icon, 'text': text, 'url': url, 'tone': tone})

    if user.can_moderate:
        received = received or latest_received(user)
        dated = ('title', 'slug', 'publish_at')
        for a in Article.objects.filter(status='published').exclude(publish_at=None).only(*dated).order_by('-publish_at')[:5]:
            add(a.publish_at, 'fa-file-lines', f'Publication « {a.title} » publiée', reverse('article_detail', args=[a.slug]), 'success')
        for g in Guelekan.objects.filter(status='published').exclude(publish_at=None).only(*dated).order_by('-publish_at')[:3]:
            add(g.publish_at, 'fa-microphone-lines', f'Gɛlɛkan « {g.title} » publié', reverse('guelekan_detail', args=[g.slug]), 'success')
        for e in Event.objects.exclude(published_at=None).only('title', 'published_at').order_by('-published_at')[:4]:
            add(e.published_at, 'fa-calendar-days', f'Événement « {e.title} » publié', reverse('event_detail', args=[e.id]), 'success')
        for app in received['applications'][:4]:
            add(app.created_at, 'fa-user-plus', f"Nouvelle demande d'adhésion de {app.full_name}",
                reverse('membership_application_detail', args=[app.pk]), 'warning')
        decided = (MembershipApplication.objects.exclude(reviewed_at=None).select_related('reviewed_by')
                   .only('full_name', 'status', 'reviewed_at', 'reviewed_by__nom', 'reviewed_by__prenom').order_by('-reviewed_at')[:4])
        for app in decided:
            by = f' par {app.reviewed_by.get_full_name()}' if app.reviewed_by else ''
            verdict = {'approved': 'validée', 'rejected': 'refusée'}.get(app.status)
            if verdict:
                add(app.reviewed_at, 'fa-user-check', f'Adhésion de {app.full_name} {verdict}{by}',
                    reverse('membership_application_detail', args=[app.pk]), 'success' if verdict == 'validée' else 'secondary')
        for m in received['messages'][:4]:
            add(m.created_at, 'fa-comments', f'Message de {m.full_name} : {m.subject}',
                reverse('contact_message_detail', args=[m.pk]), 'warning' if not m.is_read else 'secondary')
        for sub in received['subscribers'][:3]:
            add(sub.subscribed_at, 'fa-envelope', f"Nouvel abonné à l'info-lettre : {sub.email}", reverse('newsletter_list'))
        notices = PublicationNotice.objects.filter(sent_count__gt=0).prefetch_related(announced_content()).order_by('-created_at')[:3]
        for notice in notices:
            title = notice.content_object.title if notice.content_object else 'contenu supprimé'
            add(notice.created_at, 'fa-paper-plane',
                f'Annonce envoyée à {notice.sent_count} abonné(s) : « {title} »', reverse('newsletter_list'))
        for c in NewsletterCampaign.objects.exclude(sent_at=None).only('title', 'sent_at').order_by('-sent_at')[:3]:
            add(c.sent_at, 'fa-envelope-circle-check', f'Campagne « {c.title} » envoyée', reverse('newsletter_campaign_list'))
    else:
        for a in Article.objects.filter(authors=user, status='published').exclude(publish_at=None).order_by('-publish_at')[:6]:
            add(a.publish_at, 'fa-file-lines', f'Votre publication « {a.title} » a été publiée', reverse('article_detail', args=[a.slug]), 'success')
        for e in Event.objects.filter(author=user).order_by('-created_at')[:6]:
            add(e.created_at, 'fa-calendar-days', f'Vous avez créé l\'événement « {e.title} »', reverse('event_detail', args=[e.id]))

    return sorted(events, key=lambda e: e['when'], reverse=True)[:limit]
