from django.urls import path, re_path
from . import views
from .views import ProfileView, ProfileEditView, CustomPasswordChangeView
from .views import (
    newsletter_campaign_list, newsletter_campaign_create, 
    newsletter_campaign_edit, newsletter_campaign_send,
    newsletter_campaign_preview, newsletter_campaign_delete, newsletter_campaign_detail,
    
)


urlpatterns = [
    #path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('create/', views.create_user_view, name='create_user'),

    path('list/', views.user_list_view, name='user_list'),
    path('<int:id>/', views.user_detail_view, name='user_detail'),
    path('create_member/', views.create_member_view, name='create_member'),

#08_08

    path('profil/', ProfileView.as_view(), name='profile'),
    path('profil/modifier/', ProfileEditView.as_view(), name='profile_edit'),
    path('profil/mot-de-passe/', CustomPasswordChangeView.as_view(), name='password_change'),

#08_08
#17_08
    path('update/<int:pk>/', views.update_user_view, name='update_user'),
    re_path(r'^(?P<pk>[0-9]+)/site/(?P<action>afficher|masquer)/$', views.member_visibility, name='member_visibility'),
    path('<int:pk>/photo-de-la-demande/', views.member_use_application_photo, name='member_use_application_photo'),
    re_path(r'^(?P<pk>[0-9]+)/groupe/(?P<action>desactiver|reactiver)/$', views.member_group, name='member_group'),
    path('newsletter/', views.newsletter_list, name='newsletter_list'),
    path('contact-messages/', views.contact_message_list, name='contact_message_list'),
    path('contact-messages-sent/', views.sent_messages_list, name='sent_messages_list'),
    path('contact-messages/bulk/', views.contact_message_bulk, name='contact_message_bulk'),
    path('contact-messages/<int:pk>/', views.contact_message_detail, name='contact_message_detail'),
    path('contact-messages/<int:pk>/block/', views.contact_message_block, name='contact_message_block'),
    path('contact-messages/<int:pk>/unblock/', views.contact_message_unblock, name='contact_message_unblock'),
    path('contact-messages/<int:pk>/delete/', views.contact_message_delete, name='contact_message_delete'),
    path('contact-messages/<int:pk>/reply/', views.contact_message_reply, name='contact_message_reply'),
    
    path('emails/', views.email_delivery_list, name='email_delivery_list'),
    path('emails/retry/', views.email_delivery_retry, name='email_delivery_retry'),
    path('newsletter/subscribers/bulk/', views.newsletter_subscriber_bulk, name='newsletter_subscriber_bulk'),
    path('newsletter/campaigns/', newsletter_campaign_list, name='newsletter_campaign_list'),
    path('newsletter/campaigns/create/', newsletter_campaign_create, name='newsletter_campaign_create'),
    path('newsletter/campaigns/<int:pk>/', newsletter_campaign_detail, name='newsletter_campaign_detail'),
    path('newsletter/campaigns/<int:pk>/edit/', newsletter_campaign_edit, name='newsletter_campaign_edit'),
    path('newsletter/campaigns/<int:pk>/send/', newsletter_campaign_send, name='newsletter_campaign_send'),
    path('newsletter/campaigns/<int:pk>/preview/', newsletter_campaign_preview, name='newsletter_campaign_preview'),
    path('newsletter/campaigns/<int:pk>/delete/', newsletter_campaign_delete, name='newsletter_campaign_delete'),

    path('adhesions/', views.membership_application_list, name='membership_application_list'),
    path('adhesions/<int:pk>/', views.membership_application_detail, name='membership_application_detail'),
    path('adhesions/<int:pk>/<str:action>/', views.membership_application_action, name='membership_application_action'),

    path("partenaires/", views.partenaire_list, name="partenaire_list"),
    path("partenaires/create/", views.partenaire_create, name="partenaire_create"),
    path("partenaires/<int:pk>/", views.partenaire_detail, name="partenaire_detail"),
    path("partenaires/<int:pk>/edit/", views.partenaire_update, name="partenaire_update"),
    path("partenaires/<int:pk>/delete/", views.partenaire_delete, name="partenaire_delete"),
    path("partenaires/<int:pk>/toggle/", views.partenaire_toggle, name="partenaire_toggle"),
    path("dons/", views.donation_number_list, name="donation_number_list"),
    path("dons/create/", views.donation_number_create, name="donation_number_create"),
    path("dons/<int:pk>/edit/", views.donation_number_update, name="donation_number_update"),
    path("dons/<int:pk>/toggle/", views.donation_number_toggle, name="donation_number_toggle"),
    path("dons/<int:pk>/delete/", views.donation_number_delete, name="donation_number_delete"), 

]