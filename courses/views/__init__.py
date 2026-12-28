"""Connexion commune, compte et espace participant (bilingues).

- Une seule page de connexion pour tout le monde (équipe et participants) ; l'aiguillage se fait côté serveur :
  backoffice pour l'équipe, espace participant pour les comptes qui en ont un.
- La création de compte sur le site est réservée aux participants (les comptes de l'équipe se créent au backoffice).
- L'espace participant est une zone à part (barre latérale, sans l'en-tête du site) : tableau de bord, cours,
  formations, profil, mot de passe, demande d'adhésion.
"""
from .access import course_access_required, home_for, space_required
from .account import (
    PasswordResetCompleteView, PasswordResetConfirmView, PasswordResetDoneView, PasswordResetView, confirm,
    login_view, logout_view, password_change, signup, signup_done,
)
from .public import training_list
from .space import (
    course_detail, course_file, dashboard, enroll, guelekan_detail, membership, my_courses, my_trainings,
    profile, publication_detail, publications,
)

__all__ = [
    'PasswordResetCompleteView', 'PasswordResetConfirmView', 'PasswordResetDoneView', 'PasswordResetView',
    'confirm', 'course_access_required', 'course_detail', 'course_file', 'dashboard', 'enroll',
    'guelekan_detail', 'home_for', 'login_view', 'logout_view', 'membership', 'my_courses', 'my_trainings',
    'password_change', 'profile', 'publication_detail', 'publications', 'signup', 'signup_done',
    'space_required', 'training_list',
]
