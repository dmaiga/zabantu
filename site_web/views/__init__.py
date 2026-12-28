"""Vues du site public, regroupées par sujet."""
from .contact import contact
from .events import public_event_detail, public_event_ics, public_event_list
from .galleries import detail_galerie, detail_photo, liste_galeries, toutes_photos
from .members import membership_apply, membership_thanks, public_member_detail, public_member_list
from .newsletter import newsletter_subscribe, newsletter_unsubscribe
from .pages import HomeView, LEGAL_TEMPLATES, about_view, donate, legal_page
from .publications import (
    CATEGORY_LABELS, PUBLICATION_ORDER, PUBLICATION_ORDER_ASC, public_article_detail, public_article_list,
    public_guelekan_detail, public_guelekan_list,
)

__all__ = [
    'CATEGORY_LABELS', 'HomeView', 'LEGAL_TEMPLATES', 'PUBLICATION_ORDER', 'PUBLICATION_ORDER_ASC',
    'about_view', 'contact', 'detail_galerie', 'detail_photo', 'donate', 'legal_page', 'liste_galeries',
    'membership_apply', 'membership_thanks', 'newsletter_subscribe', 'newsletter_unsubscribe',
    'public_article_detail', 'public_article_list', 'public_event_detail', 'public_event_ics',
    'public_event_list', 'public_guelekan_detail', 'public_guelekan_list', 'public_member_detail',
    'public_member_list', 'toutes_photos',
]
