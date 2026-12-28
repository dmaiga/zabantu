"""
URL configuration for zabantu project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path,include
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.conf import settings
from django.views.generic import RedirectView
from site_web import seo_views
from .health import health
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy

urlpatterns = [
    path('health', health, name='health'),
    path('sitemap.xml', seo_views.sitemap, name='sitemap'),
    path('robots.txt', seo_views.robots, name='robots'),
    path('admin/', admin.site.urls),
    # Ancienne page de connexion de l'équipe : la connexion est commune (/zabantu/connexion/)
    path('auth/', RedirectView.as_view(pattern_name='login', query_string=True), name='login_legacy'),

    path('users/', include('users.urls')),              
    path('articles/', include('articles.urls')),
    path('events/', include('events.urls')),
    path('gallery/', include('gallery.urls')),
    path('intervenants/', include('intervenants.urls')),
    path('courses/', include('courses.admin_urls')),   # backoffice des formations
    
 path('password-reset/', 
         auth_views.PasswordResetView.as_view(
             template_name='users/password_reset.html',
             email_template_name='users/password_reset_email.txt',
             html_email_template_name='users/password_reset_email.html',
             subject_template_name='users/password_reset_subject.txt',
             success_url=reverse_lazy('password_reset_done')  # Utilisation du nom d'URL
         ), 
         name='password_reset'),
    
    path('password-reset/done/', 
         auth_views.PasswordResetDoneView.as_view(
             template_name='users/password_reset_done.html'
         ), 
         name='password_reset_done'),
    
    path('password-reset-confirm/<uidb64>/<token>/', 
         auth_views.PasswordResetConfirmView.as_view(
             template_name='users/password_reset_confirm.html',
             success_url=reverse_lazy('password_reset_complete')  # Utilisation du nom d'URL
         ), 
         name='password_reset_confirm'),
    
    path('password-reset/complete/', 
         auth_views.PasswordResetCompleteView.as_view(
             template_name='users/password_reset_complete.html'
         ), 
         name='password_reset_complete'),
]

# Site public : français sans préfixe (adresses inchangées), anglais sous /en/
urlpatterns += i18n_patterns(
    # L'accueil canonique est /zabantu/ (et /en/zabantu/). Les anciennes racines restent accessibles par une 301.
    path('', RedirectView.as_view(pattern_name='home', permanent=True), name='home_redirect'),
    path('zabantu/', include('site_web.urls')),
    path('zabantu/', include('courses.urls')),   # formations et compte participant
    prefix_default_language=False,
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

if settings.DEBUG_TOOLBAR:
    from debug_toolbar.toolbar import debug_toolbar_urls
    urlpatterns += debug_toolbar_urls()
