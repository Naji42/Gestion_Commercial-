# GESTION/gestion/urls.py

from django.contrib import admin
from django.urls import path, include
from commercial.views import index  # Page d'accueil redirige selon rôle


urlpatterns = [
    # Page d'accueil → redirection automatique selon le rôle utilisateur
    path('', index, name='index'),

    # Interface d'administration Django
    path('admin/', admin.site.urls),

    # Système d'authentification (login, logout, password reset)
    path('accounts/', include('django.contrib.auth.urls')),

    # Application commerciale
    path('commercial/', include('commercial.urls')),

    # ⚠️ RETIRÉ : /statistiques/ ici → déjà fourni dans commercial/urls.py
    # Ne surtout pas dupliquer l'URL, sinon conflit.
]
